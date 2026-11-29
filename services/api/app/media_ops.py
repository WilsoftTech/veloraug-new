"""Media operations, run inside the media-worker container.

    python -m app.media_ops report [--json]
    python -m app.media_ops requeue-failed (--code CODE | --reason TEXT) [--apply]
    python -m app.media_ops admission (status | pause --reason TEXT | resume)

`report` is read-only. It lists every entry in the upload and output folders
with its original's state, and says which would be eligible for cleanup and
why, or why it is excluded, with the bytes each holds. It is the dry run of
the cleanup in docs/audits/MEDIA_STORAGE_REMEDIATION_PLAN.md: nothing here
deletes a file. Deletion stays off until the owner has reviewed this report.

`requeue-failed` puts failed originals back in the queue, attempts reset, when
their source is still on disk and complete. Without --apply it only lists
them. It is how originals failed by the disk-full incident of November 2026
("Media conversion exceeded its output limit.") are converted again, without
a re-upload. It changes states only, never files.

`admission` shows or changes the manual pause on new uploads (see
app/media_admission.py). Uploads already in progress carry on. The pause is
also shown with the worker's last capacity snapshot.

All use VELORAUG_MEDIA_* settings, as the worker does, and print IDs, states
and sizes only: never paths outside the media folders, URLs or credentials.
"""

import argparse
import json
import os
import sys
import time
import uuid
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from app import media_admission
from app.db import Database
from app.media_worker import Worker, WorkerSettings

# Never touched or counted: the volume's own marker, tusd's lock files.
IGNORED_SUFFIXES = (".lock",)
# A partial upload untouched this long is listed for review. Proposed default,
# not a decision: see the remediation plan.
ABANDONED_UPLOAD_HOURS = 24


@dataclass
class Entry:
    folder: str  # "uploads" or "output"
    name: str
    original_id: str | None
    state: str | None
    bytes: int
    verdict: str  # "eligible", "review" or "excluded"
    reason: str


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
    stem = name[: -len(".info")] if name.endswith(".info") else name
    try:
        value = uuid.UUID(stem)
    except ValueError:
        return None
    return value if str(value) == stem else None


def classify(
    folder: str,
    path: Path,
    original_id: uuid.UUID | None,
    found: tuple | None,
    now: float,
) -> tuple[str, str]:
    """(verdict, reason) for one entry. Eligible only where the database says
    the files have no further use; anything uncertain is review or excluded."""
    if path.is_symlink():
        return "excluded", "symbolic link: never followed or deleted"
    if original_id is None:
        return "review", "name isn't an original's ID"
    if found is None:
        return "review", "no database record (orphan): quarantine for review"
    state, size_bytes, lease_live = found
    if lease_live:
        return "excluded", "a worker holds it under a live lease"
    if state in ("ready",):
        return "eligible", "published and verified in R2; local copy left behind"
    if state == "removed":
        return "eligible", "removed; local copy left behind"
    if state == "refused":
        return "eligible", "refused file; never kept"
    if folder == "output" and state in ("received", "failed"):
        return "eligible", "stale conversion workspace; conversion always restarts"
    if state == "uploading":
        try:
            idle = now - path.stat().st_mtime
        except OSError:
            idle = 0
        if idle >= ABANDONED_UPLOAD_HOURS * 3600:
            return "review", f"partial upload idle {idle / 3600:.0f} h: owner decides"
        return "excluded", "upload may still resume"
    if state == "failed":
        return "excluded", "failed original's source: kept so it can be requeued"
    if state == "removing":
        return "excluded", "the worker's own removal will delete it"
    return "excluded", f"needed: original is {state}"


def inventory(database: Database, upload_dir: Path, output_dir: Path) -> list[Entry]:
    entries: list[tuple[str, Path, uuid.UUID | None]] = []
    for folder, root in (("uploads", upload_dir), ("output", output_dir)):
        for item in sorted(root.iterdir()):
            if item.name.startswith(".") or item.name.endswith(IGNORED_SUFFIXES):
                continue
            entries.append((folder, item, parse_id(item.name)))
    ids = list({i for *_, i in entries if i is not None})
    found: dict[uuid.UUID, tuple] = {}
    if ids:
        with database.anonymous() as conn:
            for original_id, state, size, live in conn.execute(
                """
                select id, state, size_bytes,
                       coalesce(lease_expires_at > now(), false)
                from public.media_originals where id = any(%s)
                """,
                (ids,),
            ):
                found[original_id] = (state, size, live)
    now = time.time()
    result = []
    for folder, path, original_id in entries:
        record = found.get(original_id) if original_id else None
        verdict, reason = classify(folder, path, original_id, record, now)
        result.append(
            Entry(
                folder=folder,
                name=path.name,
                original_id=str(original_id) if original_id else None,
                state=record[0] if record else None,
                bytes=tree_bytes(path),
                verdict=verdict,
                reason=reason,
            )
        )
    return result


def summary(entries: list[Entry]) -> dict:
    totals: dict[str, dict[str, int]] = defaultdict(lambda: {"count": 0, "bytes": 0})
    for entry in entries:
        group = totals[f"{entry.verdict}: {entry.reason}"]
        group["count"] += 1
        group["bytes"] += entry.bytes
    verdicts = Counter()
    for entry in entries:
        verdicts[entry.verdict] += entry.bytes
    return {
        "by_reason": dict(sorted(totals.items())),
        "bytes_by_verdict": dict(verdicts),
    }


def queue_summary(database: Database) -> list[tuple]:
    with database.anonymous() as conn:
        return conn.execute(
            """
            select state, coalesce(failure_code, '-'), count(*),
                   coalesce(sum(size_bytes), 0),
                   min(created_at)
            from public.media_originals
            where state <> 'removed'
            group by 1, 2 order by 1, 2
            """
        ).fetchall()


def requeue_candidates(
    database: Database, upload_dir: Path, *, code: str | None, reason: str | None
) -> list[tuple[uuid.UUID, int, str]]:
    with database.anonymous() as conn:
        rows = conn.execute(
            """
            select id, size_bytes, coalesce(reason, '')
            from public.media_originals
            where state = 'failed'
              and (%(code)s::text is null or failure_code = %(code)s)
              and (%(reason)s::text is null or reason = %(reason)s)
            order by created_at
            """,
            {"code": code, "reason": reason},
        ).fetchall()
    ready = []
    for original_id, size, why in rows:
        source = upload_dir / str(original_id)
        if (
            not source.is_symlink()
            and source.is_file()
            and source.stat().st_size == size
        ):
            ready.append((original_id, size, why))
    return ready


def requeue(database: Database, ids: list[uuid.UUID]) -> int:
    with database.anonymous() as conn:
        return conn.execute(
            """
            update public.media_originals
            set state = 'received', updated_at = now(), attempts = 0,
                next_attempt_at = null, failure_code = null, reason = null,
                progress = null, lease_owner = null, lease_expires_at = null
            where id = any(%s) and state = 'failed'
            """,
            (ids,),
        ).rowcount


def admission_command(database: Database, args) -> int:
    with database.anonymous() as conn:
        if args.action != "status":
            media_admission.set_paused(
                conn, args.action == "pause", args.reason, args.by
            )
        paused, reason, changed_at, changed_by = media_admission.status(conn)
        snapshot = conn.execute(
            """
            select sampled_at, free_bytes, total_bytes, active_uploads,
                   active_owed_bytes, stale_uploads, stale_owed_bytes
            from public.media_capacity where id = 1
            """
        ).fetchone()
    print(
        f"new uploads: {'PAUSED' if paused else 'open'}"
        f" (changed {changed_at:%Y-%m-%d %H:%M} by {changed_by or '-'})"
        + (f": {reason}" if reason else "")
    )
    if snapshot is None:
        print("capacity: no snapshot from the worker yet")
    else:
        at, free, total, active, owed, stale, stale_owed = snapshot
        print(
            f"capacity at {at:%Y-%m-%d %H:%M:%S}: {gb(free)} free of {gb(total)}; "
            f"{active} active upload(s) owe {gb(owed)}; "
            f"{stale} stale upload(s) would owe {gb(stale_owed)}"
        )
    return 0


def gb(value: int) -> str:
    return f"{value / 1e9:.2f} GB"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.media_ops")
    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser("report", help="read-only storage and queue report")
    report.add_argument("--json", action="store_true")
    report.add_argument("--entries", action="store_true", help="list every entry")
    again = commands.add_parser("requeue-failed", help="requeue failed originals")
    which = again.add_mutually_exclusive_group(required=True)
    which.add_argument("--code")
    which.add_argument("--reason")
    again.add_argument("--apply", action="store_true")
    gate = commands.add_parser("admission", help="pause or resume new uploads")
    gate.add_argument("action", choices=["status", "pause", "resume"])
    gate.add_argument("--reason", default=None)
    gate.add_argument("--by", default=os.environ.get("USER", "operator"))
    args = parser.parse_args(argv)
    if args.command == "admission" and args.action == "pause" and not args.reason:
        parser.error("pause needs --reason, which admins will see")

    settings = WorkerSettings()
    database = Database(settings.database_url.get_secret_value(), max_size=1)
    database.open()
    try:
        worker = Worker(
            database,
            settings.upload_dir,
            settings.output_dir,
            policy=settings.policy(),
        )
        problem = worker.storage_problem()
        if problem is not None:
            print(f"media folders not usable: {problem}. Nothing was read or changed.")
            return 2
        if args.command == "admission":
            return admission_command(database, args)
        if args.command == "report":
            entries = inventory(database, settings.upload_dir, settings.output_dir)
            totals = summary(entries)
            queue = queue_summary(database)
            if args.json:
                print(
                    json.dumps(
                        {
                            "dry_run": True,
                            "summary": totals,
                            "queue": [[s, c, n, b, str(t)] for s, c, n, b, t in queue],
                            "entries": [asdict(e) for e in entries]
                            if args.entries
                            else None,
                        },
                        indent=2,
                    )
                )
                return 0
            print("DRY RUN: nothing is deleted or changed.\n")
            print("Queue (state, failure code, originals, declared size, oldest):")
            for state, code, count, size, oldest in queue:
                print(f"  {state:<11} {code:<22} {count:>5} {gb(size):>11}  {oldest}")
            print("\nLocal files by verdict and reason:")
            for reason, group in totals["by_reason"].items():
                print(f"  {group['count']:>5}  {gb(group['bytes']):>11}  {reason}")
            print("\nBytes by verdict:")
            for verdict, size in sorted(totals["bytes_by_verdict"].items()):
                print(f"  {verdict:<9} {gb(size)}")
            if args.entries:
                print("\nEntries:")
                for e in entries:
                    print(
                        f"  {e.folder:<7} {e.name:<42} {e.state or '-':<11} "
                        f"{gb(e.bytes):>10}  {e.verdict}: {e.reason}"
                    )
            return 0
        candidates = requeue_candidates(
            database, settings.upload_dir, code=args.code, reason=args.reason
        )
        total = sum(size for _, size, _ in candidates)
        print(
            f"{len(candidates)} failed original(s) with a complete source, {gb(total)}:"
        )
        for original_id, size, why in candidates:
            print(f"  {original_id}  {gb(size):>10}  {why[:80]}")
        if not args.apply:
            print("\nDRY RUN: nothing changed. Run again with --apply to requeue.")
            return 0
        changed = requeue(database, [i for i, _, _ in candidates])
        print(f"\nrequeued {changed} original(s)")
        return 0
    finally:
        database.close()


if __name__ == "__main__":
    sys.exit(main())
