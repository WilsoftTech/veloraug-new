"""The catalogue's embeddings: Phase 3 of docs/ai-search/.

For each published edition this builds one short text from its catalogue
details (build_document), and keeps search_documents in step with it: new
titles are embedded, changed text is embedded again, and unchanged text is
never sent twice, because each row keeps a SHA-256 of the text its vector was
made from.

Two things run this code:

- Indexer, a thread inside the API, when VELORAUG_SEMANTIC_SEARCH_INDEXER_ENABLED
  is on. Every few minutes it reads the catalogue, and sends OpenAI only what
  is new or changed.
- This module's command line, for a person: status, dry-run, backfill,
  reindex and retry-failed. Run `python -m app.search_index --help`.

Both work as veloraug_app, through Database.anonymous(), so row-level
security shows them published editions only. A draft, a hidden title or
anyone's account can't reach OpenAI from here, whatever this code does.

Nothing here holds a database transaction open while OpenAI is asked: a
batch is claimed in one short transaction, embedded, then saved in another.
A claim lasts CLAIM_FOR, so the thread and the command line, or two API
processes, don't pay for the same batch twice.
"""

import argparse
import hashlib
import logging
import re
import sys
import threading
import unicodedata
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from uuid import UUID

import psycopg

from app.ai_budget import make_ledger
from app.db import Database, DatabaseUnavailable
from app.embeddings import (
    MAX_INPUT_BYTES,
    EmbeddingError,
    EmbeddingProvider,
    cost_usd,
    estimate_tokens,
    make_provider,
)

logger = logging.getLogger("veloraug.search_index")

# Raised whenever build_document's output changes for the same details, so
# every row is embedded again with the new wording.
EMBEDDING_VERSION = 1

# How long a claimed batch is reserved for the process that claimed it. Well
# over one batch's worst case: 3 tries of 10 s, plus waits of up to 20 s.
CLAIM_FOR = timedelta(minutes=5)

# After a failure a title waits RETRY_FIRST, then twice as long after each
# further failure, up to RETRY_CAP. The provider's own retries have already
# happened by then: this is for an outage, or an account without credit.
RETRY_FIRST_SECONDS = 300
RETRY_CAP_SECONDS = 6 * 3600

# The most titles one pass embeds. The catalogue is about 200 today, so a
# first backfill fits in one pass. Phase 6's budget is the real limit.
MAX_PER_PASS = 400

# The thread's first pass waits this long after startup, so a restart isn't
# slowed and a crash loop can't spend money quickly.
FIRST_PASS_AFTER_SECONDS = 60

# Why a title is due, most urgent first: a title with no vector yet comes
# before one whose vector is merely out of date.
REASONS = ("new", "pending", "failed", "changed", "model", "forced")


@dataclass(frozen=True)
class Title:
    """What the catalogue says about one published edition."""

    edition_id: UUID
    kind: str
    title: str
    source_title: str
    original_title: str | None
    year: int | None
    genres: tuple[str, ...]
    categories: tuple[str, ...]
    vj_name: str | None
    language_name: str
    overview: str | None


_CATALOGUE = """
    select e.id, e.kind,
           case when e.test then s.title else coalesce(e.display_title, s.title) end,
           s.title, s.original_title, extract(year from s.release_date)::int,
           coalesce(s.genres, '{}'),
           array(select c.name from public.edition_categories ec
                 join public.categories c on c.id = ec.category_id
                 where ec.edition_id = e.id
                 order by lower(c.name)),
           v.name, l.name, coalesce(e.overview, s.overview)
    from public.editions e
    join public.sources s on s.id = e.source_id
    join public.languages l on l.code = e.language
    left join public.vjs v on v.id = e.vj_id
    order by e.id
"""


def read_catalogue(conn: psycopg.Connection) -> list[Title]:
    """Every edition the connection can see. As veloraug_app: published only."""
    rows = conn.execute(_CATALOGUE).fetchall()
    return [
        Title(
            edition_id=row[0],
            kind=row[1],
            title=row[2],
            source_title=row[3],
            original_title=row[4],
            year=row[5],
            genres=tuple(row[6]),
            categories=tuple(row[7]),
            vj_name=row[8],
            language_name=row[9],
            overview=row[10],
        )
        for row in rows
    ]


# --- The text that is embedded ---------------------------------------------

_SPACE = re.compile(r"\s+")


def clean(text: str | None) -> str:
    """One line of plain text: Unicode in its composed form, control and
    invisible formatting characters dropped, runs of spaces made one. The
    same details always give the same text, so the same hash."""
    if not text:
        return ""
    text = unicodedata.normalize("NFC", text)
    text = "".join(
        " " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c
        for c in text
        if unicodedata.category(c) != "Cf"
    )
    return _SPACE.sub(" ", text).strip()


def fit(text: str, limit: int) -> str:
    """`text`, cut at a word to at most `limit` bytes of UTF-8, with "…"
    when it was cut."""
    raw = text.encode("utf-8")
    if len(raw) <= limit:
        return text
    if limit < 4:
        return ""
    cut = raw[: limit - 3].decode("utf-8", "ignore")
    if " " in cut:
        cut = cut.rsplit(" ", 1)[0]
    return cut.rstrip(" ,.;:-") + "…"


def _same(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


def build_document(title: Title) -> str:
    """The text whose embedding stands for this title. Catalogue details
    only, all of them public on the title's page: no account, payment,
    device or admin data can be in it, because none is read.

        Title: Fast X
        Also known as: Fast & Furious 10
        Type: Movie
        Year: 2023
        Genres: Action, Crime
        Categories: Hollywood
        Translated into Luganda by VJ Junior
        Dom Toretto and his family are targeted by …

    The synopsis comes last and is the only part shortened to fit
    MAX_INPUT_BYTES, so the title and VJ are never cut off.
    """
    name = clean(title.title) or clean(title.source_title)
    lines = [f"Title: {name}"]
    source = clean(title.source_title)
    if source and not _same(source, name):
        lines.append(f"Also known as: {source}")
    original = clean(title.original_title)
    if original and not _same(original, name) and not _same(original, source):
        lines.append(f"Original title: {original}")
    lines.append("Type: Series" if title.kind == "series" else "Type: Movie")
    if title.year:
        lines.append(f"Year: {title.year}")
    genres = [g for g in (clean(g) for g in title.genres) if g]
    if genres:
        lines.append(f"Genres: {', '.join(genres)}")
    categories = [c for c in (clean(c) for c in title.categories) if c]
    if categories:
        lines.append(f"Categories: {', '.join(categories)}")
    language = clean(title.language_name)
    vj = clean(title.vj_name)
    if vj:
        lines.append(f"Translated into {language} by {vj}")
    elif language:
        lines.append(f"Language: {language}")
    head = fit("\n".join(lines), MAX_INPUT_BYTES)
    overview = clean(title.overview)
    room = MAX_INPUT_BYTES - len(head.encode("utf-8")) - 1
    if overview and room >= 40:
        return f"{head}\n{fit(overview, room)}"
    return head


def content_hash(content: str) -> bytes:
    return hashlib.sha256(content.encode("utf-8")).digest()


# --- What is stored, and what is due ---------------------------------------


@dataclass(frozen=True)
class Stored:
    """One search_documents row, without its text or vector."""

    edition_id: UUID
    content_hash: bytes
    model: str
    dimensions: int
    embedding_version: int
    status: str
    attempts: int
    last_error: str | None
    next_attempt_at: datetime | None
    indexed_at: datetime | None


_STORED = """
    select edition_id, content_hash, model, dimensions, embedding_version,
           status, attempts, last_error, next_attempt_at, indexed_at
    from public.search_documents
"""


def read_stored(conn: psycopg.Connection) -> tuple[dict[UUID, Stored], datetime]:
    """The rows the connection can see, and the database's time now."""
    rows = conn.execute(_STORED).fetchall()
    (now,) = conn.execute("select now()").fetchone()
    stored = {row[0]: Stored(row[0], bytes(row[1]), *row[2:]) for row in rows}
    return stored, now


@dataclass(frozen=True)
class Work:
    """A title to embed, and why."""

    edition_id: UUID
    content: str
    content_hash: bytes
    reason: str


@dataclass
class Plan:
    due: list[Work] = field(default_factory=list)
    # Due, but waiting: claimed by another process, or backing off after a
    # failure.
    waiting: list[Work] = field(default_factory=list)
    # Indexed, with the current text, model, dimensions and version.
    current: int = 0
    titles: int = 0


def plan(
    titles: Sequence[Title],
    stored: dict[UUID, Stored],
    *,
    model: str,
    dimensions: int,
    now: datetime,
    force: bool = False,
) -> Plan:
    """What needs embedding. Reads nothing and writes nothing, so a dry run
    and a real run decide the same way. `force` makes every title due, and
    ignores waits: that is a reindex."""
    result = Plan(titles=len(titles))
    for title in titles:
        content = build_document(title)
        digest = content_hash(content)
        row = stored.get(title.edition_id)
        if row is None:
            reason = "new"
        elif row.status != "indexed":
            reason = row.status
        elif row.content_hash != digest or row.embedding_version != EMBEDDING_VERSION:
            reason = "changed"
        elif row.model != model or row.dimensions != dimensions:
            reason = "model"
        elif force:
            reason = "forced"
        else:
            result.current += 1
            continue
        work = Work(title.edition_id, content, digest, reason)
        waiting = (
            not force
            and row is not None
            and row.next_attempt_at is not None
            and row.next_attempt_at > now
        )
        (result.waiting if waiting else result.due).append(work)
    result.due.sort(key=lambda w: (REASONS.index(w.reason), str(w.edition_id)))
    return result


# --- Writing ---------------------------------------------------------------


def vector_literal(vector: Sequence[float]) -> str:
    """pgvector's text form. Nine significant digits keep a 32-bit float
    exactly, which is what pgvector stores."""
    return "[" + ",".join(f"{x:.9g}" for x in vector) + "]"


def add_missing(
    conn: psycopg.Connection, work: Sequence[Work], *, model: str, dimensions: int
) -> None:
    """A pending row for each new title, so it can be claimed."""
    new = [w for w in work if w.reason == "new"]
    if not new:
        return
    with conn.cursor() as cur:
        cur.executemany(
            """
            insert into public.search_documents
              (edition_id, content, content_hash, model, dimensions,
               embedding_version)
            values (%s, %s, %s, %s, %s, %s)
            on conflict (edition_id) do nothing
            """,
            [
                (
                    w.edition_id,
                    w.content,
                    w.content_hash,
                    model,
                    dimensions,
                    EMBEDDING_VERSION,
                )
                for w in new
            ],
        )


def claim(
    conn: psycopg.Connection, work: Sequence[Work], *, force: bool = False
) -> list[Work]:
    """Reserves these titles for CLAIM_FOR. Those another process holds, or
    that are waiting after a failure, are left out, unless `force`."""
    if not work:
        return []
    rows = conn.execute(
        """
        update public.search_documents
        set next_attempt_at = now() + %(claim)s, updated_at = now()
        where edition_id = any(%(ids)s)
          and (%(force)s or next_attempt_at is null or next_attempt_at <= now())
        returning edition_id
        """,
        {"claim": CLAIM_FOR, "ids": [w.edition_id for w in work], "force": force},
    ).fetchall()
    claimed = {row[0] for row in rows}
    return [w for w in work if w.edition_id in claimed]


def save(
    conn: psycopg.Connection,
    work: Sequence[Work],
    vectors: Sequence[Sequence[float]],
    *,
    model: str,
    dimensions: int,
) -> int:
    """Stores each title's text, hash and vector together, so the text
    always describes the vector beside it. A title unpublished meanwhile is
    invisible here, and so is left alone. How many were saved."""
    saved = 0
    with conn.cursor() as cur:
        for w, vector in zip(work, vectors, strict=True):
            cur.execute(
                """
                update public.search_documents
                set content = %s, content_hash = %s, model = %s, dimensions = %s,
                    embedding_version = %s, embedding = %s::public.vector,
                    status = 'indexed', attempts = 0, last_error = null,
                    next_attempt_at = null, indexed_at = now(), updated_at = now()
                where edition_id = %s
                """,
                (
                    w.content,
                    w.content_hash,
                    model,
                    dimensions,
                    EMBEDDING_VERSION,
                    vector_literal(vector),
                    w.edition_id,
                ),
            )
            saved += cur.rowcount
    return saved


def record_failure(conn: psycopg.Connection, work: Sequence[Work], code: str) -> None:
    """Counts a failed attempt and sets when to try again: RETRY_FIRST, then
    twice as long each time, up to RETRY_CAP.

    A title without a vector is marked failed, with the error's code. One
    that has a vector, whose text has changed, keeps it and stays indexed:
    a slightly old vector serves search better than none. Its attempts and
    next try still record the failure."""
    if not work:
        return
    conn.execute(
        """
        update public.search_documents
        set attempts = least(attempts + 1, 1000),
            status = case when status = 'indexed' then 'indexed' else 'failed' end,
            last_error = case when status = 'indexed' then null else %(code)s end,
            next_attempt_at = now() + make_interval(secs => least(
              %(cap)s, %(first)s * power(2, least(attempts, 20)))),
            updated_at = now()
        where edition_id = any(%(ids)s)
        """,
        {
            "code": code,
            "cap": RETRY_CAP_SECONDS,
            "first": RETRY_FIRST_SECONDS,
            "ids": [w.edition_id for w in work],
        },
    )


def clear_waits(conn: psycopg.Connection) -> int:
    """Lets every title that failed be tried at once. How many."""
    cur = conn.execute(
        """
        update public.search_documents
        set next_attempt_at = null, updated_at = now()
        where attempts > 0 and next_attempt_at is not null
        """
    )
    return cur.rowcount


# --- One pass, and the thread ------------------------------------------------


@dataclass
class Report:
    """What one pass did. Counts only: never a title or its text."""

    due: int = 0
    waiting: int = 0
    embedded: int = 0
    failed: int = 0
    tokens: int = 0
    requests: int = 0
    error: str | None = None

    def cost_usd(self, price_per_mtok_usd: float) -> float:
        return cost_usd(self.tokens, price_per_mtok_usd)


class Indexer:
    """Keeps search_documents in step with the published catalogue."""

    def __init__(
        self,
        database: Database,
        provider: EmbeddingProvider,
        *,
        batch_size: int = 32,
        interval_seconds: float = 300,
        price_per_mtok_usd: float = 0.02,
        max_per_pass: int = MAX_PER_PASS,
        first_pass_after_seconds: float = FIRST_PASS_AFTER_SECONDS,
    ) -> None:
        self.database = database
        self.provider = provider
        self.batch_size = batch_size
        self.interval_seconds = interval_seconds
        self.price_per_mtok_usd = price_per_mtok_usd
        self.max_per_pass = max_per_pass
        self.first_pass_after_seconds = first_pass_after_seconds
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def __repr__(self) -> str:
        return f"Indexer({self.provider!r})"

    def plan(self, *, force: bool = False) -> Plan:
        """What a pass would embed now. Reads only."""
        with self.database.anonymous() as conn:
            titles = read_catalogue(conn)
            stored, now = read_stored(conn)
        return plan(
            titles,
            stored,
            model=self.provider.model,
            dimensions=self.provider.dimensions,
            now=now,
            force=force,
        )

    def run_once(self, *, force: bool = False, limit: int | None = None) -> Report:
        """Embeds what is due, a batch at a time, up to `limit` titles. Stops
        at the first failure: the next pass tries again, and an outage or an
        account without credit isn't asked over and over."""
        limit = self.max_per_pass if limit is None else limit
        report = Report()
        tried: set[UUID] = set()
        first = True
        while report.embedded + report.failed < limit and not self._stop.is_set():
            with self.database.anonymous() as conn:
                titles = read_catalogue(conn)
                stored, now = read_stored(conn)
                found = plan(
                    titles,
                    stored,
                    model=self.provider.model,
                    dimensions=self.provider.dimensions,
                    now=now,
                    force=force,
                )
                if first:
                    report.due, report.waiting = len(found.due), len(found.waiting)
                    first = False
                due = [w for w in found.due if w.edition_id not in tried]
                room = min(self.batch_size, limit - report.embedded - report.failed)
                chosen = due[:room]
                if not chosen:
                    break
                tried.update(w.edition_id for w in chosen)
                add_missing(
                    conn,
                    chosen,
                    model=self.provider.model,
                    dimensions=self.provider.dimensions,
                )
                batch = claim(conn, chosen, force=force)
            if not batch:
                continue
            try:
                result = self.provider.embed_documents([w.content for w in batch])
            except EmbeddingError as error:
                report.tokens += error.tokens
                report.requests += error.requests
                report.failed += len(batch)
                report.error = error.code
                with self.database.anonymous() as conn:
                    record_failure(conn, batch, error.code)
                break
            report.tokens += result.tokens
            report.requests += result.requests
            with self.database.anonymous() as conn:
                report.embedded += save(
                    conn,
                    batch,
                    result.vectors,
                    model=result.model,
                    dimensions=result.dimensions,
                )
        return report

    # The thread.

    def start(self) -> None:
        self._thread = threading.Thread(
            target=self._run, name="veloraug-search-indexer", daemon=True
        )
        self._thread.start()

    def close(self, timeout: float = 15) -> None:
        """Stops after the batch in hand. A batch still waiting for OpenAI
        after `timeout` is left to its claim, which expires by itself."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        if self._stop.wait(self.first_pass_after_seconds):
            return
        while True:
            self._pass()
            if self._stop.wait(self.interval_seconds):
                return

    def _pass(self) -> None:
        try:
            report = self.run_once()
        except DatabaseUnavailable as error:
            logger.warning("Search index: database unavailable: %s", error)
            return
        except Exception as error:  # A bug mustn't stop the next pass.
            logger.error("Search index pass failed: %s", type(error).__name__)
            return
        if report.embedded or report.failed:
            logger.info(
                "Search index: embedded %d, failed %d%s, %d tokens, USD %.6f",
                report.embedded,
                report.failed,
                f" ({report.error})" if report.error else "",
                report.tokens,
                report.cost_usd(self.price_per_mtok_usd),
            )


# --- Status ------------------------------------------------------------------


@dataclass
class Status:
    published: int
    current: int
    due: Counter
    waiting: int
    errors: Counter
    last_indexed_at: datetime | None

    @property
    def coverage(self) -> float:
        """Published titles whose vector is up to date, as a fraction."""
        return self.current / self.published if self.published else 1.0


def status(database: Database, *, model: str, dimensions: int) -> Status:
    with database.anonymous() as conn:
        titles = read_catalogue(conn)
        stored, now = read_stored(conn)
    found = plan(titles, stored, model=model, dimensions=dimensions, now=now)
    return Status(
        published=found.titles,
        current=found.current,
        due=Counter(w.reason for w in found.due + found.waiting),
        waiting=len(found.waiting),
        errors=Counter(r.last_error for r in stored.values() if r.last_error),
        last_indexed_at=max(
            (r.indexed_at for r in stored.values() if r.indexed_at), default=None
        ),
    )


# --- The command line ----------------------------------------------------------

PAID = ("backfill", "reindex", "retry-failed")

EPILOG = """
backfill, reindex and retry-failed send text to OpenAI and cost money. Each
prints what it would send and stops, unless given --yes. The others are free.

Run in the API's container, where its settings are:
  docker compose exec api python -m app.search_index status
"""


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.search_index",
        description="The catalogue's embeddings for AI search.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status", help="How much of the catalogue is indexed.")
    dry = commands.add_parser(
        "dry-run", help="What backfill would send, and its estimated cost."
    )
    dry.add_argument(
        "--show",
        type=int,
        default=0,
        metavar="N",
        help="Also print the first N texts that would be embedded.",
    )
    dry.add_argument("--all", action="store_true", help="As reindex would.")
    for name, text in (
        ("backfill", "Embed every new, changed or failed title now."),
        ("reindex", "Embed every title again, even unchanged ones."),
        ("retry-failed", "Clear failed titles' waits, then backfill."),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("--yes", action="store_true", help="Send and pay.")
        command.add_argument(
            "--limit",
            type=int,
            default=MAX_PER_PASS,
            metavar="N",
            help=f"At most N titles (default {MAX_PER_PASS}).",
        )
    return parser


def _print_plan(found: Plan, price: float, out) -> None:
    texts = [w.content for w in found.due]
    tokens = estimate_tokens(texts) if texts else 0
    reasons = Counter(w.reason for w in found.due)
    print(f"Published titles:    {found.titles}", file=out)
    print(f"Up to date:          {found.current}", file=out)
    print(f"To embed now:        {len(found.due)}", file=out)
    for reason in REASONS:
        if reasons[reason]:
            print(f"  {reason + ':':<18} {reasons[reason]}", file=out)
    print(f"Waiting to retry:    {len(found.waiting)}", file=out)
    print(f"Estimated tokens:    {tokens}", file=out)
    print(f"Estimated cost:      USD {cost_usd(tokens, price):.6f}", file=out)


def main(
    argv: Sequence[str] | None = None,
    *,
    settings=None,
    provider=None,
    database: Database | None = None,
    out=sys.stdout,
) -> int:
    """0 when it worked, 1 when embedding failed, 2 when it couldn't start."""
    args = _parser().parse_args(argv)
    if settings is None:
        from app.config import Settings

        settings = Settings()
    owned = database is None
    if database is None:
        if settings.database_url is None:
            print("VELORAUG_DATABASE_URL isn't set.", file=out)
            return 2
        database = Database(settings.database_url.get_secret_value(), max_size=1)
        database.open()
    price = settings.openai_price_per_mtok_usd
    model, dimensions = (
        settings.openai_embedding_model,
        settings.openai_embedding_dimensions,
    )
    if provider is not None:
        model, dimensions = provider.model, provider.dimensions
    try:
        if args.command == "status":
            found = status(database, model=model, dimensions=dimensions)
            print(f"Model:               {model}, {dimensions} dimensions", file=out)
            print(f"Published titles:    {found.published}", file=out)
            print(
                f"Up to date:          {found.current} ({found.coverage:.1%})", file=out
            )
            for reason in REASONS:
                if found.due[reason]:
                    print(f"  {reason + ':':<18} {found.due[reason]}", file=out)
            print(f"Waiting to retry:    {found.waiting}", file=out)
            for code, count in sorted(found.errors.items()):
                print(f"Failed, {code + ':':<12} {count}", file=out)
            last = found.last_indexed_at
            print(
                f"Last embedded:       {last.isoformat() if last else 'never'}",
                file=out,
            )
            return 0

        if args.command == "dry-run":
            with database.anonymous() as conn:
                titles = read_catalogue(conn)
                stored, now = read_stored(conn)
            found = plan(
                titles,
                stored,
                model=model,
                dimensions=dimensions,
                now=now,
                force=args.all,
            )
            print(f"Model:               {model}, {dimensions} dimensions", file=out)
            _print_plan(found, price, out)
            for work in found.due[: max(0, args.show)]:
                print(f"\n--- {work.edition_id} ({work.reason}) ---", file=out)
                print(work.content, file=out)
            return 0

        if provider is None:
            # The budget applies here as in the API: same limits, same ledger.
            provider = make_provider(settings, make_ledger(settings, database))
        if provider is None:
            print("VELORAUG_OPENAI_API_KEY isn't set.", file=out)
            return 2
        indexer = Indexer(
            database,
            provider,
            batch_size=settings.embedding_batch_size,
            price_per_mtok_usd=price,
        )
        force = args.command == "reindex"
        found = indexer.plan(force=force)
        _print_plan(found, price, out)
        if args.command == "retry-failed":
            print(f"Waits to clear:      {len(found.waiting)}", file=out)
        if not args.yes:
            print("\nNothing was sent. Add --yes to embed these and pay.", file=out)
            return 0
        if args.command == "retry-failed":
            with database.anonymous() as conn:
                print(f"Cleared the wait on {clear_waits(conn)} titles.", file=out)
        report = indexer.run_once(force=force, limit=max(0, args.limit))
        print(f"\nEmbedded:            {report.embedded}", file=out)
        print(
            f"Failed:              {report.failed}"
            + (f" ({report.error})" if report.error else ""),
            file=out,
        )
        print(f"Requests:            {report.requests}", file=out)
        print(f"Billed tokens:       {report.tokens}", file=out)
        print(f"Cost:                USD {report.cost_usd(price):.6f}", file=out)
        return 1 if report.error else 0
    except DatabaseUnavailable as error:
        print(f"The database couldn't be reached: {error}", file=out)
        return 2
    finally:
        if owned:
            database.close()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    sys.exit(main())
