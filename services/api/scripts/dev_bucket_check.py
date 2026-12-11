"""Which files in the development bucket are safe to remove. Read-only.

The development bucket, veloraug-dev, costs storage each month. Films
converted on this PC are published there first and copied to production with
copy_to_production.py. Since originals aren't kept (decided 29 November 2026),
a film not yet copied may exist nowhere else. This check says which files
already have an identical copy in production, and which don't.

Run by the owner, from services/api, with the same two connections as
copy_to_production.py, set in the terminal only:

    $env:VELORAUG_COPY_FROM_DATABASE_URL = "<development owner, direct>"
    $env:VELORAUG_COPY_TO_DATABASE_URL = "<production owner, direct>"
    .\\.venv\\Scripts\\python.exe scripts\\dev_bucket_check.py
    .\\.venv\\Scripts\\python.exe scripts\\dev_bucket_check.py --out safe.txt

It changes nothing: both databases are opened read-only, and R2 is only
listed. --out writes the keys that are safe to remove, one a line, for a
later step to delete.

Each file in the development bucket gets one verdict:

safe       an identical copy (same key, same size) is in production, and,
           for a film's files, production has that original as ready. An
           image is safe only if no development row missing from production
           still names it.
original   originals/<id>, an uploaded original kept in Infrequent Access
           before 19 November 2026, whose film is ready on production.
           Originals aren't kept in R2 (owner's decision), so this is
           removable too, but it is listed apart: production has no copy.
keep       anything else: a film or image not, or not whole, in production.
           Removing it would lose it, or break a later copy.
test       a test edition's film, not on production. Removable if the
           test isn't needed.
unknown    a file no development row names. Listed for the owner to look at.

Removing a safe film's files from development also stops it playing in the
development app. Production isn't affected.
"""

import argparse
import re
import sys
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path

import psycopg

API_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(API_DIR))

from migrations.connection import UnsafeConnection  # noqa: E402
from scripts.copy_to_production import (  # noqa: E402
    FROM_URL,
    TO_URL,
    Files,
    R2Files,
    check_pair,
    connection_url,
)

FILM = re.compile(r"movies/([0-9a-f-]{36})/([0-9a-f-]{36})/")
ORIGINAL = re.compile(r"originals/([0-9a-f-]{36})")
IMAGE_PREFIXES = ("posters/", "vjs/")
VERDICTS = ("safe", "original", "keep", "test", "unknown")


@dataclass
class Film:
    """What development's database says about one original."""

    item_id: str
    edition_id: str
    title: str
    season: int | None
    episode: int | None
    test: bool
    status: str

    @property
    def name(self) -> str:
        if self.season is None:
            return self.title
        return f"{self.title} S{self.season:02d}E{self.episode or 0:02d}"


@dataclass
class Facts:
    """Everything the verdicts need, read from both databases."""

    # Development: original ID -> its film.
    dev_films: dict[str, Film] = field(default_factory=dict)
    # Production: IDs of originals that are ready.
    prod_ready: set[str] = field(default_factory=set)
    # Image keys that a development row missing from production still names.
    held_images: set[str] = field(default_factory=set)


@dataclass
class Group:
    """Files that share one verdict and one reason: a film, or an image."""

    verdict: str
    label: str
    reason: str
    keys: list[str] = field(default_factory=list)
    bytes: int = 0


def read_facts(dev: psycopg.Connection, prod: psycopg.Connection) -> Facts:
    facts = Facts()
    for row in dev.execute(
        """
        select o.id::text, i.id::text, e.id::text, e.display_title,
               i.season, i.episode, e.test, e.status
        from public.media_originals o
        join public.items i on i.id = o.item_id
        join public.editions e on e.id = i.edition_id
        """
    ):
        facts.dev_films[row[0]] = Film(*row[1:])
    facts.prod_ready = {
        r[0]
        for r in prod.execute(
            "select id::text from public.media_originals where state = 'ready'"
        )
    }
    prod_editions = {r[0] for r in prod.execute("select id::text from public.editions")}
    prod_vjs = {r[0] for r in prod.execute("select id::text from public.vjs")}
    for edition_id, poster, backdrop, _vj_id, photo in dev.execute(
        """
        select e.id::text, e.poster_path, e.backdrop_path, v.id::text, v.photo_path
        from public.editions e join public.vjs v on v.id = e.vj_id
        """
    ):
        if edition_id not in prod_editions:
            facts.held_images.update(p for p in (poster, backdrop, photo) if p)
    for vj_id, photo in dev.execute("select id::text, photo_path from public.vjs"):
        if vj_id not in prod_vjs and photo:
            facts.held_images.add(photo)
    facts.held_images = {p for p in facts.held_images if p.startswith(IMAGE_PREFIXES)}
    return facts


def classify(
    dev_files: dict[str, int],
    prod_files: Callable[[str], dict[str, int]],
    facts: Facts,
) -> list[Group]:
    """A verdict for every file in development. prod_files(prefix) lists
    production's files under a prefix, with their sizes."""
    groups: dict[tuple[str, str], Group] = {}

    def add(key: str, verdict: str, label: str, reason: str) -> None:
        group = groups.setdefault((label, verdict), Group(verdict, label, reason))
        group.keys.append(key)
        group.bytes += dev_files[key]

    films: dict[str, list[str]] = defaultdict(list)
    images: list[str] = []
    for key in dev_files:
        if m := FILM.match(key):
            films[m.group(0)].append(key)
        elif key.startswith(IMAGE_PREFIXES):
            images.append(key)
        elif m := ORIGINAL.match(key):
            film = facts.dev_films.get(m.group(1))
            if m.group(1) in facts.prod_ready:
                label = film.name if film else m.group(1)
                add(
                    key,
                    "original",
                    label,
                    "uploaded original; film ready on production",
                )
            elif film:
                add(
                    key,
                    "keep",
                    film.name,
                    f"original; film not on production ({film.status})",
                )
            else:
                add(key, "unknown", key, "original no development row names")
        else:
            add(key, "unknown", key, "not a film, original or image path")

    for folder, keys in films.items():
        original_id = FILM.match(folder).group(2)
        film = facts.dev_films.get(original_id)
        label = film.name if film else folder
        there = prod_files(folder)
        missing = [k for k in keys if there.get(k) != dev_files[k]]
        if original_id in facts.prod_ready and not missing:
            verdict, reason = "safe", "identical in production"
        elif original_id in facts.prod_ready:
            verdict = "keep"
            reason = (
                f"on production, but {len(missing)} of {len(keys)} "
                "files differ or are missing there"
            )
        elif film is None:
            verdict, reason = "unknown", "no development row names this original"
        elif film.test:
            verdict, reason = "test", "test edition, not on production"
        else:
            verdict, reason = "keep", f"only copy: not on production ({film.status})"
        for key in keys:
            add(key, verdict, label, reason)

    for key in images:
        there = prod_files(key)
        if key in facts.held_images:
            add(key, "keep", key, "named by a development row not yet on production")
        elif there.get(key) == dev_files[key]:
            add(key, "safe", "images", "identical in production")
        else:
            add(key, "keep", key, "image not in production")

    return sorted(groups.values(), key=lambda g: (VERDICTS.index(g.verdict), g.label))


def gb(n: int) -> str:
    return f"{n / 1024**3:.2f} GB"


def report(groups: Iterable[Group], say: Callable[[str], None] = print) -> None:
    groups = list(groups)
    for verdict in VERDICTS:
        these = [g for g in groups if g.verdict == verdict]
        if not these:
            continue
        files = sum(len(g.keys) for g in these)
        size = sum(g.bytes for g in these)
        say(f"\n{verdict.upper()}: {files} files, {gb(size)}")
        for g in these:
            say(f"  {gb(g.bytes):>10}  {len(g.keys):>6} files  {g.label}: {g.reason}")
    say("\nTotals:")
    for verdict in VERDICTS:
        size = sum(g.bytes for g in groups if g.verdict == verdict)
        if size:
            say(f"  {verdict:<8} {gb(size)}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--dev-bucket", default="veloraug-dev")
    parser.add_argument("--prod-bucket", default="veloraug")
    parser.add_argument("--out", type=Path, help="write the safe keys here, one a line")
    args = parser.parse_args()
    if args.dev_bucket == args.prod_bucket:
        print("Refused: the two buckets must differ")
        return 1

    try:
        dev_url, prod_url = connection_url(FROM_URL), connection_url(TO_URL)
        dev_text, prod_text = check_pair(dev_url, prod_url)
    except UnsafeConnection as error:
        print(f"Refused: {error}")
        return 1
    print(f"Development: {dev_text}, bucket {args.dev_bucket}")
    print(f"Production:  {prod_text}, bucket {args.prod_bucket}")

    from pydantic import ValidationError

    from app.media_publisher import R2Settings, R2Store
    from scripts.check_r2 import load_env_file

    load_env_file()
    try:
        settings = R2Settings(bucket=args.dev_bucket)
    except ValidationError as error:
        print(f"R2 isn't set up in .env.r2: {error.errors()[0]['msg']}")
        return 1
    if not settings.configured:
        print("R2 isn't set up: fill in services/api/.env.r2")
        return 1
    files: Files = R2Files(R2Store(settings).client)

    with (
        psycopg.connect(dev_url, autocommit=True) as dev,
        psycopg.connect(prod_url, autocommit=True) as prod,
    ):
        for conn in (dev, prod):
            conn.execute("set default_transaction_read_only = on")
        facts = read_facts(dev, prod)

    print(f"Listing {args.dev_bucket}...")
    dev_files = files.list(args.dev_bucket, "")
    total = gb(sum(dev_files.values()))
    print(f"{len(dev_files)} files, {total}. Comparing with production...")
    groups = classify(dev_files, lambda p: files.list(args.prod_bucket, p), facts)
    report(groups)

    if args.out:
        safe = sorted(k for g in groups if g.verdict == "safe" for k in g.keys)
        args.out.write_text("".join(f"{k}\n" for k in safe), encoding="utf-8")
        print(f"\nWrote {len(safe)} safe keys to {args.out}")
    print("\nNothing was changed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
