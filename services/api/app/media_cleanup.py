"""Storage cleanup: what local media can go, and doing it safely.

Every entry in the upload and output folders, and in their quarantine
folders, gets a verdict and a stable category from the database's view of
its original (classify):

    eligible  published_leftover  ready: published and verified; local copy left
              removed_leftover    removed: deleted by an admin; local copy left
              refused_leftover    refused: never kept
              stale_workspace     output of an original back in the queue or failed
              expired_upload      uploading, idle past the resume window
              quarantine_expired  in quarantine longer than orphan_quarantine_hours
    review    orphan              no database record
              unknown_name        not an original's ID
              abandoned_upload    uploading, idle past review_upload_hours
              failed_retained     failed, source kept longer than failed_review_days
    excluded  everything else, including anything leased, a symbolic link, an
              upload that may still resume, and a failed original's source

Nothing is ever chosen by age, size or name alone: the category comes from the
original's state, and age only narrows it.

Cleaner.run() does only the categories it is asked for, and only when
VELORAUG_MEDIA_CLEANUP_ENABLED is true. Without --apply, or with cleanup
disabled, it is a dry run of exactly what would happen. For each entry:

1. a 'pending' row in media_cleanup_actions, committed;
2. in a transaction, the original's row is locked (FOR UPDATE, so the worker
   can't claim it meanwhile), the entry is classified again, and its path
   is checked: directly in its media folder (or its quarantine), not a
   symbolic link, on the same filesystem as the folder, never the folder
   itself. If anything changed, it is skipped;
3. the action:
   - delete: the files go, with the row still locked;
   - expire: the upload is marked removed, as the uploader's own Remove does,
     and committed; only then do its files go. A crash between leaves a
     removed original's files, which the next run sees as removed_leftover;
   - quarantine: moved to <folder>/.quarantine/<UTC time>/, never deleted
     here. quarantine_expired deletes it later. Moving is reversible: move
     the file back by hand;
4. the row is set done, skipped or failed.

One cleaner runs at a time (an advisory lock), and rows left 'pending' by a
run that died are marked 'interrupted' by the next. Running twice does
nothing more: what is gone is no longer listed.
"""

import logging
import os
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import audit
from app.db import Database
from app.media_publisher import remove_tree

logger = logging.getLogger("veloraug.media_cleanup")

QUARANTINE = ".quarantine"
STAMP = "%Y%m%dT%H%M%SZ"
# "velorac" in ASCII, apart from the admission lock.
CLEANUP_LOCK = 0x76656C6F726163
# tusd's lock files: an upload whose .lock exists is being written now.
LOCK_SUFFIX = ".lock"
INFO_SUFFIX = ".info"

ACTIONS = {
    "published_leftover": "delete",
    "removed_leftover": "delete",
    "refused_leftover": "delete",
    "stale_workspace": "delete",
    "expired_upload": "expire",
    "abandoned_upload": "expire",
    "orphan": "quarantine",
    "unknown_name": "quarantine",
    "quarantine_expired": "delete",
}


class CleanupDisabled(Exception):
    """VELORAUG_MEDIA_CLEANUP_ENABLED isn't true."""


class CleanupBusy(Exception):
    """Another cleanup run holds the lock."""


class CleanupSettings(BaseSettings):
    """VELORAUG_MEDIA_CLEANUP_* environment variables. Off unless enabled."""

    model_config = SettingsConfigDict(
        env_prefix="VELORAUG_MEDIA_CLEANUP_",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )

    enabled: bool = False
    review_upload_hours: int = Field(24, ge=1)
    # After the 14-day resume token, so an upload that can still resume is
    # never ended.
    upload_expiry_hours: int = Field(15 * 24, ge=24)
    orphan_quarantine_hours: int = Field(72, ge=1)
    failed_review_days: int = Field(7, ge=1)
    # Categories the worker cleans by itself, comma-separated. Empty: never.
    auto_categories: str = ""
    interval_seconds: int = Field(900, ge=60)

    @field_validator("auto_categories")
    @classmethod
    def known_categories(cls, value: str) -> str:
        names = [n.strip() for n in value.split(",") if n.strip()]
        unknown = [n for n in names if n not in ACTIONS]
        if unknown:
            raise ValueError(f"unknown cleanup categories: {', '.join(unknown)}")
        return ",".join(names)

    def policy(self) -> "CleanupPolicy":
        values = self.model_dump()
        values["auto_categories"] = tuple(
            n for n in self.auto_categories.split(",") if n
        )
        return CleanupPolicy(**values)


@dataclass(frozen=True)
class CleanupPolicy:
    enabled: bool = False
    review_upload_hours: int = 24
    upload_expiry_hours: int = 15 * 24
    orphan_quarantine_hours: int = 72
    failed_review_days: int = 7
    auto_categories: tuple[str, ...] = ()
    interval_seconds: int = 900


@dataclass
class Entry:
    folder: str  # "uploads", "output" or "quarantine"
    name: str  # an original's ID, a file name, or "<origin>/<stamp>/<name>"
    original_id: str | None
    state: str | None
    bytes: int
    verdict: str  # "eligible", "review" or "excluded"
    category: str
    reason: str


@dataclass
class RunResult:
    run_id: uuid.UUID
    applied: bool
    planned: list[Entry] = field(default_factory=list)
    outcomes: Counter = field(default_factory=Counter)
    bytes_freed: int = 0


def tree_bytes(path: Path) -> int:
    """Bytes under a path, never following a symbolic link."""
    if path.is_symlink():
        return 0
    if path.is_file():
        return path.stat().st_size
    total = 0
    for root, _dirs, files in os.walk(path, followlinks=False):
        for name in files:
            try:
                item = Path(root) / name
                if not item.is_symlink():
                    total += item.stat().st_size
            except OSError:
                continue
    return total


def parse_id(name: str) -> uuid.UUID | None:
    stem = name[: -len(INFO_SUFFIX)] if name.endswith(INFO_SUFFIX) else name
    try:
        value = uuid.UUID(stem)
    except ValueError:
        return None
    return value if str(value) == stem else None


def unsafe(root: Path, path: Path, parent: Path | None = None) -> str | None:
    """Why `path` mustn't be touched, or None. It must sit directly in
    `parent` (the media folder, or a quarantine folder inside it), not be a
    symbolic link, not be the folder itself, and be on the folder's
    filesystem, so nothing mounted inside can be reached."""
    parent = parent or root
    try:
        if path.is_symlink():
            return "symbolic link"
        if root.is_symlink() or not root.is_dir():
            return "media folder missing"
        if path.resolve() == root.resolve():
            return "the media folder itself"
        if path.parent.resolve() != parent.resolve():
            return "outside its folder"
        if not parent.resolve().is_relative_to(root.resolve()):
            return "outside the media folder"
        if path.lstat().st_dev != root.stat().st_dev:
            return "on another filesystem"
    except FileNotFoundError:
        return "gone"
    return None


class Cleaner:
    def __init__(
        self,
        database: Database,
        upload_dir: Path,
        output_dir: Path,
        policy: CleanupPolicy | None = None,
        operator: str = "worker",
        clock=time.time,
    ) -> None:
        self.database = database
        self.roots = {"uploads": upload_dir, "output": output_dir}
        self.policy = policy or CleanupPolicy()
        self.operator = operator[:100] or "worker"
        self.clock = clock
        self._last_auto = float("-inf")

    # --- What is there --------------------------------------------------------

    def classify(
        self, folder: str, path: Path, original_id, record, now: float
    ) -> tuple[str, str, str]:
        """(verdict, category, reason) for one entry."""
        p = self.policy
        if path.is_symlink():
            return "excluded", "symlink", "symbolic link: never followed or deleted"
        if original_id is None:
            return "review", "unknown_name", "name isn't an original's ID"
        if record is None:
            return (
                "review",
                "orphan",
                "no database record (orphan): quarantine for review",
            )
        state, _size, lease_live, created, updated = record
        if lease_live:
            return "excluded", "leased", "a worker holds it under a live lease"
        if state == "ready":
            return (
                "eligible",
                "published_leftover",
                "published and verified in R2; local copy left behind",
            )
        if state == "removed":
            return "eligible", "removed_leftover", "removed; local copy left behind"
        if state == "refused":
            return "eligible", "refused_leftover", "refused file; never kept"
        if folder == "output" and state in ("received", "failed"):
            return (
                "eligible",
                "stale_workspace",
                "stale conversion workspace; conversion always restarts",
            )
        uploads = self.roots["uploads"]
        if state == "uploading":
            data = uploads / str(original_id)
            if (uploads / f"{original_id}{LOCK_SUFFIX}").exists():
                return "excluded", "active_upload", "tusd is writing it now"
            try:
                touched = data.lstat().st_mtime
            except OSError:
                touched = 0.0
            idle = now - max(touched, created)
            hours = idle / 3600
            if hours >= p.upload_expiry_hours:
                return (
                    "eligible",
                    "expired_upload",
                    f"partial upload idle {hours:.0f} h, past the resume window",
                )
            if hours >= p.review_upload_hours:
                return (
                    "review",
                    "abandoned_upload",
                    f"partial upload idle {hours:.0f} h: owner decides",
                )
            return "excluded", "active_upload", "upload may still resume"
        if state == "failed":
            days = (now - updated) / 86400
            if days >= p.failed_review_days:
                return (
                    "review",
                    "failed_retained",
                    f"failed {days:.0f} days ago; source kept: requeue or discard",
                )
            return (
                "excluded",
                "failed_source",
                "failed original's source: kept so it can be requeued",
            )
        if state == "removing":
            return "excluded", "removing", "the worker's own removal will delete it"
        return "excluded", "needed", f"needed: original is {state}"

    def _records(self, conn, ids) -> dict:
        found = {}
        for original_id, state, size, live, created, updated in conn.execute(
            """
            select id, state, size_bytes,
                   coalesce(lease_expires_at > now(), false),
                   extract(epoch from created_at), extract(epoch from updated_at)
            from public.media_originals where id = any(%s)
            """,
            (list(ids),),
        ):
            found[original_id] = (state, size, live, float(created), float(updated))
        return found

    def _listing(self) -> list[tuple[str, Path, uuid.UUID | None]]:
        entries = []
        for folder, root in self.roots.items():
            names = {p.name for p in root.iterdir()}
            for item in sorted(root.iterdir()):
                name = item.name
                if name.startswith(".") or name.endswith(LOCK_SUFFIX):
                    continue
                # An upload's .info goes with its data file.
                if name.endswith(INFO_SUFFIX) and name[: -len(INFO_SUFFIX)] in names:
                    continue
                entries.append((folder, item, parse_id(name)))
        return entries

    def _quarantined(self, now: float) -> list[Entry]:
        found = []
        hours = self.policy.orphan_quarantine_hours
        for origin, root in self.roots.items():
            base = root / QUARANTINE
            if base.is_symlink() or not base.is_dir():
                continue
            for stamp_dir in sorted(base.iterdir()):
                try:
                    stamped = datetime.strptime(stamp_dir.name, STAMP)
                    age = now - stamped.replace(tzinfo=UTC).timestamp()
                except ValueError:
                    age = None
                for item in sorted(stamp_dir.iterdir()) if stamp_dir.is_dir() else []:
                    if item.is_symlink():
                        verdict, category, reason = (
                            "excluded",
                            "symlink",
                            "symbolic link: never followed or deleted",
                        )
                    elif age is not None and age >= hours * 3600:
                        verdict, category, reason = (
                            "eligible",
                            "quarantine_expired",
                            f"in quarantine {age / 3600:.0f} h",
                        )
                    else:
                        verdict, category, reason = (
                            "excluded",
                            "quarantined",
                            "in quarantine: move it back to keep it",
                        )
                    found.append(
                        Entry(
                            folder="quarantine",
                            name=f"{origin}/{stamp_dir.name}/{item.name}",
                            original_id=None,
                            state=None,
                            bytes=tree_bytes(item),
                            verdict=verdict,
                            category=category,
                            reason=reason,
                        )
                    )
        return found

    def inventory(self) -> list[Entry]:
        listing = self._listing()
        ids = {i for *_, i in listing if i is not None}
        records = {}
        if ids:
            with self.database.anonymous() as conn:
                records = self._records(conn, ids)
        now = self.clock()
        result = []
        for folder, path, original_id in listing:
            record = records.get(original_id) if original_id else None
            verdict, category, reason = self.classify(
                folder, path, original_id, record, now
            )
            size = tree_bytes(path)
            if folder == "uploads" and original_id is not None:
                info = path.with_name(f"{original_id}{INFO_SUFFIX}")
                if info != path and info.is_file() and not info.is_symlink():
                    size += info.stat().st_size
            result.append(
                Entry(
                    folder=folder,
                    name=path.name,
                    original_id=str(original_id) if original_id else None,
                    state=record[0] if record else None,
                    bytes=size,
                    verdict=verdict,
                    category=category,
                    reason=reason,
                )
            )
        return result + self._quarantined(now)

    # --- Doing it --------------------------------------------------------------

    def plan(self, categories) -> list[Entry]:
        wanted = set(categories)
        unknown = wanted - set(ACTIONS)
        if unknown:
            raise ValueError(
                f"unknown cleanup categories: {', '.join(sorted(unknown))}"
            )
        return [e for e in self.inventory() if e.category in wanted]

    def run(self, categories, *, apply: bool) -> RunResult:
        result = RunResult(run_id=uuid.uuid4(), applied=apply)
        result.planned = self.plan(categories)
        if not apply:
            return result
        if not self.policy.enabled:
            raise CleanupDisabled("VELORAUG_MEDIA_CLEANUP_ENABLED isn't true")
        with self.database.anonymous() as lock:
            (got,) = lock.execute(
                "select pg_try_advisory_xact_lock(%s)", (CLEANUP_LOCK,)
            ).fetchone()
            if not got:
                raise CleanupBusy("another cleanup is running")
            with self.database.anonymous() as conn:
                conn.execute(
                    """
                    update public.media_cleanup_actions
                    set status = 'interrupted', finished_at = now(),
                        detail = 'the run that started it stopped'
                    where status = 'pending'
                    """
                )
            for entry in result.planned:
                outcome, freed = self._act(result.run_id, entry)
                result.outcomes[outcome] += 1
                result.bytes_freed += freed
        audit.event(
            "media.cleanup_run",
            count=sum(result.outcomes.values()),
            free_bytes=result.bytes_freed,
        )
        logger.info(
            "cleanup %s: %s, %s bytes freed",
            result.run_id,
            dict(result.outcomes),
            result.bytes_freed,
        )
        return result

    def maybe_run_auto(self) -> RunResult | None:
        """The worker's routine cleanup: only the auto_categories, at most
        every interval_seconds, and only when cleanup is enabled."""
        p = self.policy
        now = self.clock()
        if not (p.enabled and p.auto_categories):
            return None
        if now - self._last_auto < p.interval_seconds:
            return None
        self._last_auto = now
        try:
            return self.run(p.auto_categories, apply=True)
        except CleanupBusy:
            return None

    def write_preview(self) -> int:
        """The dry run's summary by category, for the admin dashboard, which
        can't see the media folders. Nothing is changed on disk."""
        groups: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])
        for entry in self.inventory():
            group = groups[(entry.category, entry.verdict)]
            group[0] += 1
            group[1] += entry.bytes
        with self.database.anonymous() as conn:
            conn.execute("delete from public.media_cleanup_preview")
            for (category, verdict), (count, size) in groups.items():
                conn.execute(
                    """
                    insert into public.media_cleanup_preview
                      (category, verdict, entries, bytes, sampled_at)
                    values (%s, %s, %s, %s, now())
                    on conflict (category) do update set
                      verdict = excluded.verdict,
                      entries = public.media_cleanup_preview.entries
                        + excluded.entries,
                      bytes = public.media_cleanup_preview.bytes + excluded.bytes
                    """,
                    (category, verdict, count, size),
                )
        return len(groups)

    def run_requests(self) -> str | None:
        """Does the oldest cleanup an admin asked for, if any. Refused, and
        said so, while cleanup is disabled on the server. Answers its
        outcome, or None when nothing was asked."""
        with self.database.anonymous() as conn:
            row = conn.execute(
                """
                update public.media_cleanup_requests set status = 'running'
                where id = (
                  select id from public.media_cleanup_requests
                  where status = 'pending' order by id
                  for update skip locked limit 1
                )
                returning id, categories, requested_by
                """
            ).fetchone()
        if row is None:
            return None
        request_id, categories, requested_by = row

        def finish(state, detail=None, run_id=None, freed=None):
            with self.database.anonymous() as conn:
                conn.execute(
                    """
                    update public.media_cleanup_requests
                    set status = %s, detail = %s, run_id = %s, bytes_freed = %s,
                        finished_at = now()
                    where id = %s
                    """,
                    (state, detail and detail[:300], run_id, freed, request_id),
                )
            return state

        if not self.policy.enabled:
            return finish(
                "refused",
                "Cleanup is disabled on the server "
                "(VELORAUG_MEDIA_CLEANUP_ENABLED). Nothing was changed.",
            )
        operator, self.operator = self.operator, f"admin:{requested_by}"[:100]
        try:
            result = self.run(categories, apply=True)
        except CleanupBusy:
            with self.database.anonymous() as conn:
                conn.execute(
                    "update public.media_cleanup_requests set status = 'pending' "
                    "where id = %s",
                    (request_id,),
                )
            return "pending"
        except Exception as error:
            logger.exception("cleanup request %s failed", request_id)
            return finish("failed", type(error).__name__)
        finally:
            self.operator = operator
        outcomes = ", ".join(f"{n} {k}" for k, n in sorted(result.outcomes.items()))
        return finish(
            "done", outcomes or "nothing to clean", result.run_id, result.bytes_freed
        )

    def _paths(self, entry: Entry) -> tuple[Path, Path, Path]:
        """(root, parent folder, path) of an entry."""
        if entry.folder == "quarantine":
            origin, stamp, name = entry.name.split("/", 2)
            root = self.roots[origin]
            parent = root / QUARANTINE / stamp
            return root, parent, parent / name
        root = self.roots[entry.folder]
        return root, root, root / entry.name

    def _record(self, run_id, entry: Entry, action: str) -> int:
        with self.database.anonymous() as conn:
            (action_id,) = conn.execute(
                """
                insert into public.media_cleanup_actions
                  (run_id, folder, name, original_id, category, action, bytes,
                   operator)
                values (%s, %s, %s, %s, %s, %s, %s, %s)
                returning id
                """,
                (
                    run_id,
                    entry.folder,
                    entry.name[:255],
                    entry.original_id,
                    entry.category,
                    action,
                    entry.bytes,
                    self.operator,
                ),
            ).fetchone()
        return action_id

    def _finish(self, action_id: int, status: str, detail: str | None, size: int):
        with self.database.anonymous() as conn:
            conn.execute(
                """
                update public.media_cleanup_actions
                set status = %s, detail = %s, bytes = %s, finished_at = now()
                where id = %s
                """,
                (status, (detail or None) and detail[:300], size, action_id),
            )

    def _act(self, run_id, entry: Entry) -> tuple[str, int]:
        action = ACTIONS[entry.category]
        action_id = self._record(run_id, entry, action)
        try:
            outcome, detail, freed = self._act_locked(entry, action)
        except Exception as error:  # a file that won't go, the database
            logger.warning("cleanup of %s failed: %s", entry.name, error)
            self._finish(action_id, "failed", type(error).__name__, 0)
            return "failed", 0
        self._finish(action_id, outcome, detail, freed)
        return outcome, freed

    def _act_locked(self, entry: Entry, action: str) -> tuple[str, str | None, int]:
        root, parent, path = self._paths(entry)
        problem = unsafe(root, path, parent)
        if problem is not None:
            return "skipped", problem, 0
        original_id = uuid.UUID(entry.original_id) if entry.original_id else None
        expired = False
        with self.database.anonymous() as conn:
            if entry.folder != "quarantine":
                record = None
                if original_id is not None:
                    # Lock the row, so the worker can't claim it meanwhile. A
                    # removed row can't be locked by the media role; it is
                    # final, so read it plainly.
                    row = conn.execute(
                        """
                        select state from public.media_originals where id = %s
                        """,
                        (original_id,),
                    ).fetchone()
                    if row is not None and row[0] != "removed":
                        conn.execute(
                            "select 1 from public.media_originals where id = %s "
                            "for update",
                            (original_id,),
                        )
                    record = self._records(conn, [original_id]).get(original_id)
                _, category, _ = self.classify(
                    entry.folder, path, original_id, record, self.clock()
                )
                if category != entry.category:
                    return "skipped", f"changed: now {category}", 0
            size = tree_bytes(path) + (
                tree_bytes(path.with_name(path.name + INFO_SUFFIX))
                if entry.folder == "uploads"
                else 0
            )
            if action == "expire":
                hours = (self.clock() - self._idle_since(original_id)) / 3600
                changed = conn.execute(
                    """
                    update public.media_originals
                    set state = 'removed', updated_at = now(), reason = %s
                    where id = %s and state = 'uploading'
                    """,
                    (
                        f"Removed after {hours:.0f} hours without progress.",
                        original_id,
                    ),
                ).rowcount
                if not changed:
                    return "skipped", "no longer uploading", 0
                expired = True
            elif action == "delete":
                self._delete(entry, path)
            elif action == "quarantine":
                self._quarantine(root, entry, path)
        if expired:
            # Only after the commit above, as the uploader's own Remove does.
            self._delete(entry, path)
        freed = 0 if action == "quarantine" else size
        return "done", None, freed

    def _idle_since(self, original_id: uuid.UUID) -> float:
        data = self.roots["uploads"] / str(original_id)
        try:
            return data.lstat().st_mtime
        except OSError:
            return self.clock()

    def _delete(self, entry: Entry, path: Path) -> None:
        if path.is_dir():
            remove_tree(path, strict=True)
        else:
            path.unlink(missing_ok=True)
        if entry.folder == "uploads":
            for suffix in (INFO_SUFFIX, LOCK_SUFFIX):
                extra = path.with_name(path.name + suffix)
                if not extra.is_symlink():
                    extra.unlink(missing_ok=True)

    def _quarantine(self, root: Path, entry: Entry, path: Path) -> None:
        stamp = datetime.fromtimestamp(self.clock(), UTC).strftime(STAMP)
        target = root / QUARANTINE / stamp
        target.mkdir(parents=True, exist_ok=True)
        os.replace(path, target / path.name)
        info = path.with_name(path.name + INFO_SUFFIX)
        if entry.folder == "uploads" and info.is_file() and not info.is_symlink():
            os.replace(info, target / info.name)


def summary(entries: list[Entry]) -> dict:
    totals: dict[str, dict[str, int]] = defaultdict(lambda: {"count": 0, "bytes": 0})
    verdicts = Counter()
    for entry in entries:
        group = totals[f"{entry.verdict}: {entry.category}: {entry.reason}"]
        group["count"] += 1
        group["bytes"] += entry.bytes
        verdicts[entry.verdict] += entry.bytes
    return {
        "by_reason": dict(sorted(totals.items())),
        "bytes_by_verdict": dict(verdicts),
    }


def history(database: Database, limit: int = 50) -> list[tuple]:
    with database.anonymous() as conn:
        return conn.execute(
            """
            select created_at, status, action, category, folder, name, bytes,
                   detail, operator
            from public.media_cleanup_actions
            order by created_at desc limit %s
            """,
            (limit,),
        ).fetchall()


def discard_failed(database: Database, original_id: uuid.UUID) -> bool:
    """Marks a failed original for removal; the worker deletes its files."""
    with database.anonymous() as conn:
        return (
            conn.execute(
                """
                update public.media_originals
                set state = 'removing', updated_at = now(), progress = null,
                    next_attempt_at = null, lease_owner = null,
                    lease_expires_at = null
                where id = %s and state = 'failed'
                """,
                (original_id,),
            ).rowcount
            == 1
        )


__all__ = [
    "ACTIONS",
    "Cleaner",
    "CleanupBusy",
    "CleanupDisabled",
    "CleanupPolicy",
    "CleanupSettings",
    "Entry",
    "discard_failed",
    "history",
    "summary",
    "unsafe",
]
