"""Media operations, run inside the media-worker container.

    python -m app.media_ops report [--json]
    python -m app.media_ops requeue-failed (--code CODE | --reason TEXT) [--apply]
    python -m app.media_ops admission (status | pause --reason TEXT | resume)
    python -m app.media_ops cleanup --category NAME[,NAME] [--apply]
    python -m app.media_ops cleanup-history [--limit N]
    python -m app.media_ops discard-failed --id ID [--apply]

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

`cleanup` runs app/media_cleanup.py for the categories named, and nothing
else. Without --apply it prints exactly what would be done. --apply works
only with VELORAUG_MEDIA_CLEANUP_ENABLED=true, and records every action in
media_cleanup_actions, which `cleanup-history` shows. `discard-failed` marks
one failed original for removal, so the worker deletes its source.

All use VELORAUG_MEDIA_* settings, as the worker does, and print IDs, states
and sizes only: never paths outside the media folders, URLs or credentials.
"""

import argparse
import json
import os
import sys
import uuid
from dataclasses import asdict
from pathlib import Path

from app import media_admission
from app.db import Database
from app.media_cleanup import (
    ACTIONS,
    Cleaner,
    CleanupBusy,
    CleanupDisabled,
    CleanupPolicy,
    CleanupSettings,
    Entry,
    discard_failed,
    history,
    summary,
)
from app.media_worker import Worker, WorkerSettings


def inventory(
    database: Database,
    upload_dir: Path,
    output_dir: Path,
    policy: CleanupPolicy | None = None,
) -> list[Entry]:
    """Every local entry with its verdict and category: see app/media_cleanup.py."""
    return Cleaner(database, upload_dir, output_dir, policy).inventory()


def queue_summary(database: Database) -> list[tuple]:
    with database.anonymous() as conn:
        return conn.execute(
            """
            select state, coalesce(failure_code, '-'), count(*),
                   -- bigint, not sum()'s numeric, which --json can't write.
                   coalesce(sum(size_bytes), 0)::bigint,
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


def cleanup_command(database: Database, settings, args) -> int:
    categories = [c.strip() for c in args.category.split(",") if c.strip()]
    unknown = [c for c in categories if c not in ACTIONS]
    if unknown:
        print(f"unknown categories: {', '.join(unknown)}")
        print(f"known: {', '.join(sorted(ACTIONS))}")
        return 2
    cleaner = Cleaner(
        database,
        settings.upload_dir,
        settings.output_dir,
        CleanupSettings().policy(),
        operator=args.by,
    )
    try:
        result = cleaner.run(categories, apply=args.apply)
    except CleanupDisabled:
        print(
            "Cleanup is disabled. Set VELORAUG_MEDIA_CLEANUP_ENABLED=true for this "
            "command once the dry run has been reviewed. Nothing was changed."
        )
        return 3
    except CleanupBusy:
        print("Another cleanup is running. Nothing was changed.")
        return 4
    total = sum(e.bytes for e in result.planned)
    verb = "Done" if result.applied else "DRY RUN: would act on"
    print(f"{verb} {len(result.planned)} entr(y/ies), {gb(total)}:")
    for e in result.planned:
        print(
            f"  {ACTIONS[e.category]:<10} {e.folder}/{e.name}  {gb(e.bytes)}  "
            f"{e.category}: {e.reason}"
        )
    if result.applied:
        print()
        print(f"outcomes: {dict(result.outcomes)}; freed {gb(result.bytes_freed)}")
        print(f"run {result.run_id}: see `cleanup-history`")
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
    clean = commands.add_parser("cleanup", help="clean named categories")
    clean.add_argument("--category", required=True)
    clean.add_argument("--apply", action="store_true")
    clean.add_argument("--by", default=os.environ.get("USER", "operator"))
    past = commands.add_parser("cleanup-history", help="recent cleanup actions")
    past.add_argument("--limit", type=int, default=50)
    drop = commands.add_parser("discard-failed", help="remove one failed original")
    drop.add_argument("--id", required=True, type=uuid.UUID)
    drop.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "admission" and args.action == "pause" and not args.reason:
        parser.error("pause needs --reason, which admins will see")

    settings = WorkerSettings()
    # Cleanup holds its lock on one connection while acting on another.
    database = Database(settings.database_url.get_secret_value(), max_size=3)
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
        if args.command == "cleanup":
            return cleanup_command(database, settings, args)
        if args.command == "cleanup-history":
            for row in history(database, args.limit):
                at, status, action, category, folder, name, size, detail, by = row
                print(
                    f"  {at:%Y-%m-%d %H:%M} {status:<11} {action:<10} "
                    f"{category:<19} {folder}/{name}  {gb(size)}  {by}"
                    + (f"  ({detail})" if detail else "")
                )
            return 0
        if args.command == "discard-failed":
            if not args.apply:
                print(f"DRY RUN: would mark {args.id} for removal if it is failed.")
                return 0
            done = discard_failed(database, args.id)
            print("marked for removal" if done else "not failed: nothing changed")
            return 0 if done else 1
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
                        f"{gb(e.bytes):>10}  {e.verdict}: {e.category}: {e.reason}"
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
