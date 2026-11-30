"""Compares the database with the R2 bucket. Read-only.

For every published (ready) original it checks, from R2 itself:
- the master playlist is there, and lists the qualities the database has;
- each quality's playlist is there, and every file it names exists and
  isn't empty;
- each quality has its download.mp4;
- the bytes streamed match what `media_renditions` recorded.

It then accounts for everything else in the bucket: folders with no
original in the database, files of originals that aren't ready (a publish
in progress or failed, a removal not finished, or left after one), the
originals kept under originals/ before 19 November 2026, and anything
outside movies/ and originals/.

Run on the server, in the media worker's container, which has R2's keys
and the media role's database connection:

    docker compose -f infra/compose.prod.yaml exec media-worker \\
        python -m app.media_reconcile               # summary
    ... python -m app.media_reconcile --entries     # every finding
    ... python -m app.media_reconcile --item <id>   # one film or episode
    ... python -m app.media_reconcile --json

It only lists the bucket and reads playlists: it never writes or deletes
anything, in R2 or the database, and prints IDs, never keys or addresses.
The database is read first and the bucket after. A film whose state
changes during the run is re-read and left out, so a publish or removal
that happens meanwhile isn't reported as a problem.

Exit status: 0 when every published film is whole, 1 when one isn't, 2 when
the check couldn't run. Leftovers and orphans cost storage but don't break
playback, so they don't change the status.
"""

import argparse
import json
import sys
import uuid
from collections import defaultdict
from collections.abc import Callable
from dataclasses import asdict, dataclass, field

from app.db import Database
from app.media_publisher import (
    R2Settings,
    R2Store,
    Store,
    ladder_height,
    parse_master,
    playlist_files,
)
from app.media_worker import WorkerSettings
from app.playback import DOWNLOAD_FILE

MOVIES = "movies/"
ORIGINALS = "originals/"
MASTER = "master.m3u8"
INDEX = "index.m3u8"
# Playlists are small. A larger one is not one FFmpeg wrote.
PLAYLIST_LIMIT = 4 * 1024**2

# Findings that mean a published film doesn't play, or plays only in part.
PROBLEMS = ("ready_missing", "ready_broken")
# Findings that cost storage or a feature, without breaking playback.
WARNINGS = ("ready_bytes_differ", "ready_no_download", "ready_extra")
# What is in the bucket outside published films.
LEFTOVERS = (
    "not_ready",
    "unknown",
    "legacy_original",
    "other",
)

DESCRIPTIONS = {
    "ready_missing": "published, but nothing in R2",
    "ready_broken": "published, but a playlist or a file it names is missing",
    "ready_bytes_differ": "published, but the bytes streamed differ from the database",
    "ready_no_download": "published, but a quality has no download.mp4",
    "ready_extra": "published, with files no playlist names",
    "not_ready": "files of an original that isn't ready",
    "unknown": "a folder under movies/ with no such original",
    "legacy_original": "an original kept under originals/ (before 19 Nov 2026)",
    "other": "outside movies/ and originals/",
}


@dataclass
class Finding:
    category: str
    original_id: str | None
    item_id: str | None
    state: str | None
    objects: int
    bytes: int
    detail: str


@dataclass
class Report:
    objects: int = 0
    bytes: int = 0
    ready_films: int = 0
    ready_bytes: int = 0
    findings: list[Finding] = field(default_factory=list)

    def by_category(self) -> dict[str, tuple[int, int, int]]:
        """category -> (findings, objects, bytes). A film with several
        findings in one category counts its objects and bytes once."""
        totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
        counted: set[tuple[str, str]] = set()
        for finding in self.findings:
            row = totals[finding.category]
            row[0] += 1
            if finding.original_id is not None:
                key = (finding.category, finding.original_id)
                if key in counted:
                    continue
                counted.add(key)
            row[1] += finding.objects
            row[2] += finding.bytes
        return {name: tuple(row) for name, row in totals.items()}

    @property
    def broken(self) -> bool:
        return any(f.category in PROBLEMS for f in self.findings)


@dataclass(frozen=True)
class Original:
    id: uuid.UUID
    item_id: uuid.UUID
    state: str


# --- Reading the database ------------------------------------------------------


def load_originals(
    database: Database, item: uuid.UUID | None = None
) -> tuple[dict[uuid.UUID, Original], dict[uuid.UUID, dict[int, int]]]:
    """Every original, and each one's qualities: height -> bytes streamed."""
    where = "where item_id = %s" if item else ""
    args = (item,) if item else ()
    with database.anonymous() as conn:
        originals = {
            row[0]: Original(*row)
            for row in conn.execute(
                f"select id, item_id, state from public.media_originals {where}",
                args,
            ).fetchall()
        }
        renditions: dict[uuid.UUID, dict[int, int]] = defaultdict(dict)
        for original_id, height, size in conn.execute(
            "select original_id, height, size_bytes from public.media_renditions"
        ).fetchall():
            if original_id in originals:
                renditions[original_id][height] = size
    return originals, dict(renditions)


def states_now(database: Database, ids: list[uuid.UUID]) -> dict[uuid.UUID, str]:
    """The states of these originals now. A purged one is left out."""
    if not ids:
        return {}
    with database.anonymous() as conn:
        rows = conn.execute(
            "select id, state from public.media_originals where id = any(%s)",
            (ids,),
        ).fetchall()
    return dict(rows)


# --- Comparing -----------------------------------------------------------------


def _as_uuid(text: str) -> uuid.UUID | None:
    try:
        return uuid.UUID(text)
    except ValueError:
        return None


def group(listing: dict[str, tuple[int, str | None]]):
    """Splits a bucket listing into movies/<item>/<original>/ folders,
    originals/<id> objects, and everything else."""
    folders: dict[tuple[str, str], dict[str, int]] = defaultdict(dict)
    legacy: dict[str, int] = {}
    other: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for key, (size, _etag) in listing.items():
        if key.startswith(MOVIES):
            parts = key[len(MOVIES) :].split("/", 2)
            if len(parts) == 3 and parts[2]:
                folders[(parts[0], parts[1])][parts[2]] = size
                continue
        elif key.startswith(ORIGINALS):
            legacy[key[len(ORIGINALS) :]] = size
            continue
        top = key.split("/", 1)[0] + "/" if "/" in key else key
        other[top][0] += 1
        other[top][1] += size
    return folders, legacy, other


def check_ready(
    files: dict[str, int],
    heights: dict[int, int],
    read: Callable[[str], str],
) -> list[tuple[str, str]]:
    """What is wrong with one published film's files: (category, detail).
    `files` is relative path -> size; `read` gives a playlist's text."""
    found: list[tuple[str, str]] = []
    if MASTER not in files:
        return [("ready_broken", "no master playlist")]
    try:
        qualities = parse_master(read(MASTER))
    except Exception as error:  # noqa: BLE001 - reported as the finding
        return [("ready_broken", f"master playlist unreadable: {type(error).__name__}")]
    if not qualities:
        return [("ready_broken", "master playlist names no quality")]
    named = {MASTER}
    listed_heights = set()
    for quality in qualities:
        try:
            listed_heights.add(ladder_height(quality))
        except ValueError:
            found.append(("ready_broken", f"quality folder {quality.name!r}"))
            continue
        playlist = f"{quality.name}/{INDEX}"
        # A quality whose playlist can't be read is reported once, as broken,
        # rather than also as files nothing names.
        unread = {p for p in files if p.startswith(quality.name + "/")}
        if playlist not in files:
            found.append(("ready_broken", f"{quality.name}: no playlist"))
            named.update(unread)
            continue
        named.add(playlist)
        if files[playlist] > PLAYLIST_LIMIT:
            found.append(("ready_broken", f"{quality.name}: playlist too large"))
            named.update(unread)
            continue
        try:
            text = read(playlist)
        except Exception as error:  # noqa: BLE001 - reported as the finding
            found.append(
                (
                    "ready_broken",
                    f"{quality.name}: playlist unreadable: {type(error).__name__}",
                )
            )
            named.update(unread)
            continue
        if "#EXT-X-ENDLIST" not in text:
            found.append(("ready_broken", f"{quality.name}: playlist not finished"))
        chunks = playlist_files(text)
        missing = [n for n in chunks if files.get(f"{quality.name}/{n}", 0) == 0]
        if missing:
            found.append(
                (
                    "ready_broken",
                    f"{quality.name}: {len(missing)} of {len(chunks)} files "
                    f"missing or empty, first {missing[0][:40]}",
                )
            )
        named.update(f"{quality.name}/{n}" for n in chunks)
        download = f"{quality.name}/{DOWNLOAD_FILE}"
        if files.get(download, 0) == 0:
            found.append(("ready_no_download", quality.name))
        named.add(download)
        expected = heights.get(ladder_height(quality))
        streamed = sum(
            size
            for path, size in files.items()
            if path.startswith(quality.name + "/") and path != download
        )
        # Missing chunks already make it broken; their bytes would differ too.
        if expected is not None and expected != streamed and not missing:
            found.append(
                (
                    "ready_bytes_differ",
                    f"{quality.name}: {streamed} bytes in R2, {expected} recorded",
                )
            )
    if heights and listed_heights != set(heights):
        found.append(
            (
                "ready_broken",
                "qualities differ: playlist "
                f"{sorted(listed_heights)}, database {sorted(heights)}",
            )
        )
    extra = [path for path in files if path not in named]
    if extra:
        found.append(("ready_extra", f"{len(extra)} files, first {extra[0][:60]}"))
    return found


def compare(
    originals: dict[uuid.UUID, Original],
    renditions: dict[uuid.UUID, dict[int, int]],
    listing: dict[str, tuple[int, str | None]],
    read: Callable[[str], str],
) -> Report:
    """The whole comparison. `read(key)` gives an object's text."""
    report = Report(
        objects=len(listing), bytes=sum(size for size, _ in listing.values())
    )
    folders, legacy, other = group(listing)
    add = report.findings.append

    for (item_text, original_text), files in sorted(folders.items()):
        original_id = _as_uuid(original_text)
        original = originals.get(original_id) if original_id else None
        count, size = len(files), sum(files.values())
        if original is None or str(original.item_id) != item_text:
            detail = "no such original"
            if original is not None:
                detail = f"the original belongs to item {original.item_id}"
            add(Finding("unknown", original_text, item_text, None, count, size, detail))
            continue
        if original.state != "ready":
            add(
                Finding(
                    "not_ready",
                    str(original.id),
                    item_text,
                    original.state,
                    count,
                    size,
                    _not_ready_note(original.state),
                )
            )
            continue
        report.ready_films += 1
        report.ready_bytes += size
        prefix = f"{MOVIES}{item_text}/{original_text}/"

        def read_file(path: str, prefix: str = prefix) -> str:
            return read(prefix + path)

        for category, detail in check_ready(
            files, renditions.get(original.id, {}), read_file
        ):
            add(
                Finding(
                    category, str(original.id), item_text, "ready", count, size, detail
                )
            )

    for original in originals.values():
        key = (str(original.item_id), str(original.id))
        if original.state == "ready" and key not in folders:
            add(
                Finding(
                    "ready_missing",
                    str(original.id),
                    str(original.item_id),
                    "ready",
                    0,
                    0,
                    "no files under its folder",
                )
            )

    for name, size in sorted(legacy.items()):
        original_id = _as_uuid(name)
        original = originals.get(original_id) if original_id else None
        add(
            Finding(
                "legacy_original",
                name,
                str(original.item_id) if original else None,
                original.state if original else None,
                1,
                size,
                "kept in R2 before originals were deleted once published",
            )
        )
    for top, (count, size) in sorted(other.items()):
        add(Finding("other", None, None, None, count, size, top))
    return report


def _not_ready_note(state: str) -> str:
    return {
        "publishing": "a publish in progress or being retried",
        "failed": "left by a failed publish; removed if the film is discarded",
        "removing": "a removal in progress",
        "removed": "left after removal",
        "refused": "left after the file was refused",
    }.get(state, "left by an earlier publish attempt")


def settle(report: Report, before: dict[uuid.UUID, Original], now: dict) -> int:
    """Drops findings about originals whose state changed during the run.
    Answers how many were dropped."""
    kept, dropped = [], 0
    for finding in report.findings:
        original_id = _as_uuid(finding.original_id) if finding.original_id else None
        original = before.get(original_id) if original_id else None
        if original is not None and now.get(original.id) != original.state:
            dropped += 1
            continue
        kept.append(finding)
    report.findings = kept
    return dropped


def run(
    database: Database, store: Store, item: uuid.UUID | None = None
) -> tuple[Report, int]:
    """Reads the database, then the bucket, then re-reads what it flags."""
    originals, renditions = load_originals(database, item)
    prefix = f"{MOVIES}{item}/" if item else ""
    listing = store.list(prefix)

    def read(key: str) -> str:
        size = listing.get(key, (0, None))[0]
        if not size:
            return ""
        return store.read_range(key, 0, size).decode("utf-8", errors="replace")

    report = compare(originals, renditions, listing, read)
    flagged = [
        o.id
        for o in originals.values()
        if any(f.original_id == str(o.id) for f in report.findings)
    ]
    dropped = settle(report, originals, states_now(database, flagged))
    return report, dropped


# --- Output --------------------------------------------------------------------


def _gb(size: int) -> str:
    return f"{size / 1e9:,.1f} GB"


def render(report: Report, dropped: int, entries: bool) -> str:
    lines = [
        f"Bucket: {report.objects:,} objects, {_gb(report.bytes)}.",
        f"Published films in R2: {report.ready_films:,}, {_gb(report.ready_bytes)}.",
    ]
    totals = report.by_category()
    if not totals:
        lines.append(
            "Every published film is whole, and nothing else is in the bucket."
        )
    for heading, names in (
        ("Problems: playback is affected", PROBLEMS),
        ("Warnings", WARNINGS),
        ("Other files in the bucket", LEFTOVERS),
    ):
        present = [n for n in names if n in totals]
        if not present:
            continue
        lines += ["", heading + ":"]
        for name in present:
            count, objects, size = totals[name]
            lines.append(
                f"  {name:<19} {count:>5}  {objects:>9,} objects  {_gb(size):>10}"
                f"  {DESCRIPTIONS[name]}"
            )
    if dropped:
        lines += [
            "",
            f"{dropped} finding(s) left out: their film changed during the run.",
        ]
    if entries and report.findings:
        lines += ["", "Entries:"]
        order = {name: i for i, name in enumerate(PROBLEMS + WARNINGS + LEFTOVERS)}
        for f in sorted(report.findings, key=lambda f: order[f.category]):
            lines.append(
                f"  {f.category:<19} original {f.original_id or '-'}  "
                f"item {f.item_id or '-'}  {f.state or '-'}  "
                f"{f.objects} objects, {_gb(f.bytes)}: {f.detail}"
            )
    elif report.findings:
        lines += ["", "Add --entries to list each one."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--entries", action="store_true", help="list every finding")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--item", type=uuid.UUID, help="one film or episode only")
    args = parser.parse_args(argv)
    r2 = R2Settings()
    if not r2.configured:
        print("R2 isn't set up here, so there is nothing to compare.", file=sys.stderr)
        return 2
    settings = WorkerSettings()
    database = Database(settings.database_url.get_secret_value(), max_size=1)
    try:
        database.open()
        report, dropped = run(database, R2Store(r2), args.item)
    except Exception as error:  # noqa: BLE001 - the type only, never a secret
        print(f"The check couldn't run: {type(error).__name__}.", file=sys.stderr)
        return 2
    finally:
        database.close()
    if args.json:
        print(
            json.dumps(
                {
                    "objects": report.objects,
                    "bytes": report.bytes,
                    "ready_films": report.ready_films,
                    "ready_bytes": report.ready_bytes,
                    "left_out": dropped,
                    "totals": {
                        k: dict(zip(("findings", "objects", "bytes"), v, strict=True))
                        for k, v in report.by_category().items()
                    },
                    "findings": [asdict(f) for f in report.findings],
                },
                indent=2,
            )
        )
    else:
        print(render(report, dropped, args.entries))
    return 1 if report.broken else 0


if __name__ == "__main__":
    sys.exit(main())
