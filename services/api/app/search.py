"""Hybrid search for viewers: Phase 4 of docs/ai-search/.

GET /api/v1/editions?q= keeps its parameters and its answer. When
VELORAUG_SEMANTIC_SEARCH_ENABLED is off, viewer.list_editions answers it
exactly as before, and nothing here runs. When it is on, this module ranks
the answer instead, from several lists of candidates:

- exact: the query is a title or a VJ's name, ignoring case, spaces and
  punctuation. These come first, always, in every mode.
- contains: today's search, the query inside a title or a VJ's name.
- trigram: titles and VJ names that look like the query, so "fsat x" and
  "spiderman" still find "Fast X" and "Spider-Man" (pg_trgm).
- words: the query's words in the synopsis, genres and categories, with
  English stemming, so "escaping" finds "escape" (full-text search).
- meaning: the titles whose embedding is nearest the query's (pgvector).

VELORAUG_SEMANTIC_SEARCH_MODE picks the lists:

    lexical   exact, then contains + trigram + words. Never asks OpenAI.
    semantic  exact, then meaning.
    hybrid    exact, then contains + trigram + words + meaning.

The lists are merged by Reciprocal Rank Fusion: a title scores 1 / (60 +
its place) in each list it is in, and the scores are added. Places, not
scores, so a cosine distance and a trigram similarity never need putting on
one scale. Without the query's embedding (too short, or OpenAI failed), the
semantic and hybrid modes answer as lexical does.

Everything runs in Database.anonymous(), where row-level security shows
published editions and their search_documents rows only, and the same
filters as today's search apply to every list. Every candidate is ranked,
then the page is cut from the ranking, so pages never repeat or skip a title
while the catalogue stays the same.

Nothing here logs or keeps the query. Before a query is embedded it passes
Phase 5's guards: see app/query_vectors.py.
"""

import logging
import threading
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

import psycopg

from app import audit
from app.embeddings import EmbeddingError, EmbeddingProvider
from app.query_vectors import (
    NOT_PROVIDER_FAULTS,
    CircuitBreaker,
    InFlight,
    NameBook,
    QueryCache,
    QueryVector,
    as_float32,
    cache_key,
    looks_personal,
    name_forms,
    normalise_query,
)
from app.search_index import vector_literal
from app.viewer import _AGES, _SERVABLE, _SUMMARY, _SUMMARY_COLUMNS, EditionSummary

logger = logging.getLogger("veloraug.search")

MODES = ("lexical", "semantic", "hybrid")

# Reciprocal Rank Fusion's constant, from Cormack, Clarke and Büttcher
# (2009). Larger makes the top places count less against the rest.
RRF_K = 60

# The most titles each list contributes. The catalogue has about 200
# published editions, so this is all of any useful list.
CANDIDATES_PER_LIST = 50

# pg_trgm's word_similarity, 0 to 1: how much of the query appears, with
# small typos, somewhere in a title or VJ name. pg_trgm's own default for
# its <% operator is 0.6; a little lower lets "fsat x" find "Fast X".
TRIGRAM_MIN = 0.5

# Full-text search's language. Synopses, genres and categories come from
# TMDB in English, so stemming helps ("escaping" finds "escape"), and
# English stop words ("the", "about") are dropped, so they don't match every
# synopsis. Titles and VJ names aren't stemmed: trigram and contains read
# them as they are.
FTS_CONFIG = "english"

# Rank 1 is a title, original title or TMDB title; rank 2 a VJ's name.
EXACT_TITLE, EXACT_VJ = 1, 2

_TITLE = "case when e.test then s.title else e.display_title end"


def _norm(sql: str) -> str:
    """Lower case, every run of non-letters and non-digits one space."""
    return f"btrim(regexp_replace(lower({sql}), '[^[:alnum:]]+', ' ', 'g'))"


def _like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


@dataclass(frozen=True)
class Candidate:
    """A title one list or more found, with what each list saw."""

    summary: EditionSummary
    published_at: datetime | None
    exact: int | None
    contains: bool
    starts: bool
    sort_title: str
    trigram: float
    words: float | None
    distance: float | None

    @property
    def id(self) -> UUID:
        return self.summary.id


def _newest_first(c: Candidate) -> tuple:
    """The tie-break everywhere: newest published first, then by ID, so the
    order never depends on how the database happened to return rows."""
    when = c.published_at or datetime.min.replace(tzinfo=UTC)
    return (-when.timestamp(), str(c.id))


def read_candidates(
    conn: psycopg.Connection,
    query: str,
    *,
    vector: QueryVector | None = None,
    min_similarity: float = 0.0,
    kind: str | None = None,
    vj: str | None = None,
    language: str | None = None,
    genre: str | None = None,
    category: str | None = None,
) -> list[Candidate]:
    """Every published, servable title, within the filters, that any list
    could rank, with each list's measure. One query, and an exact scan: at a
    few hundred titles that is quicker than any index.

    The query and its vector are always parameters, never part of the SQL.
    """
    where = [_SERVABLE]
    params: dict = {
        **_AGES,
        "q": query,
        "lower_q": query.lower(),
        "contains": f"%{_like(query.lower())}%",
        "starts": f"{_like(query.lower())}%",
        "trigram_min": TRIGRAM_MIN,
    }
    if kind:
        where.append("e.kind = %(kind)s")
        params["kind"] = kind
    if vj:
        where.append("v.slug = %(vj)s")
        params["vj"] = vj
    if language:
        where.append("e.language = %(language)s")
        params["language"] = language
    if genre:
        where.append("%(genre)s = any(s.genres)")
        params["genre"] = genre
    if category:
        where.append(
            "exists (select from public.edition_categories ec "
            "join public.categories c on c.id = ec.category_id "
            "where ec.edition_id = e.id and c.slug = %(category)s)"
        )
        params["category"] = category

    if vector is not None:
        # The CASE keeps pgvector from ever comparing vectors of different
        # lengths: a row made by another model or at another length gets no
        # distance, instead of failing the whole query.
        params.update(
            vector=vector_literal(vector.vector),
            model=vector.model,
            dimensions=vector.dimensions,
            max_distance=1.0 - min_similarity,
        )
        distance = """
            case when d.status = 'indexed' and d.model = %(model)s
                      and d.dimensions = %(dimensions)s
                 then (d.embedding operator(public.<=>) %(vector)s::public.vector)
            end
        """
        documents = "left join public.search_documents d on d.edition_id = e.id"
        near = "or c.distance <= %(max_distance)s"
    else:
        distance, documents, near = "null::float8", "", ""

    title = f"lower({_TITLE})"
    rows = conn.execute(
        f"""
        select * from (
          select {_SUMMARY}, e.published_at,
            case
              when {_norm(_TITLE)} = {_norm("%(q)s")}
                or {_norm("s.title")} = {_norm("%(q)s")}
                or {_norm("s.original_title")} = {_norm("%(q)s")} then {EXACT_TITLE}
              when {_norm("v.name")} = {_norm("%(q)s")}
                or {_norm("regexp_replace(v.name, '^\\s*vj\\s+', '', 'i')")}
                   = {_norm("%(q)s")} then {EXACT_VJ}
            end as exact,
            ({title} like %(contains)s or lower(s.title) like %(contains)s
              or lower(coalesce(v.name, '')) like %(contains)s) as contains,
            {title} like %(starts)s as starts,
            {title} as sort_title,
            greatest(
              public.word_similarity(%(lower_q)s, {title}),
              public.word_similarity(%(lower_q)s, lower(s.title)),
              public.word_similarity(%(lower_q)s, lower(coalesce(v.name, '')))
            ) as trigram,
            case when t.doc @@ w.query
                 then ts_rank_cd(t.doc, w.query, 1)::float8 end as words,
            ({distance})::float8 as distance
          from public.editions e
          join public.sources s on s.id = e.source_id
          join public.languages l on l.code = e.language
          left join public.vjs v on v.id = e.vj_id
          {documents}
          -- Any of the query's words, not all: plainto_tsquery joins them
          -- with & (and); its output is well formed, so & becomes | (or).
          cross join (
            select replace(
              plainto_tsquery('{FTS_CONFIG}', %(q)s)::text, ' & ', ' | '
            )::tsquery as query
          ) w
          cross join lateral (
            select to_tsvector('{FTS_CONFIG}',
              coalesce(e.overview, s.overview, '') || ' '
              || array_to_string(coalesce(s.genres, '{{}}'), ' ') || ' '
              || coalesce((select string_agg(c.name, ' ')
                           from public.edition_categories ec
                           join public.categories c on c.id = ec.category_id
                           where ec.edition_id = e.id), '')
            ) as doc
          ) t
          where {" and ".join(where)}
        ) c
        where c.exact is not null or c.contains or c.trigram >= %(trigram_min)s
           or c.words is not null {near}
        """,
        params,
    ).fetchall()
    n = _SUMMARY_COLUMNS
    return [
        Candidate(
            summary=EditionSummary(*row[:n]),
            published_at=row[n],
            exact=row[n + 1],
            contains=row[n + 2],
            starts=row[n + 3],
            sort_title=row[n + 4] or "",
            trigram=float(row[n + 5] or 0.0),
            words=row[n + 6],
            distance=row[n + 7],
        )
        for row in rows
    ]


# --- The lists, and how they are merged ----------------------------------------


def contains_list(candidates: Sequence[Candidate]) -> list[Candidate]:
    """Today's search and its order: titles starting with the query first,
    then by title, then newest."""
    found = [c for c in candidates if c.contains]
    found.sort(key=_newest_first)
    found.sort(key=lambda c: (not c.starts, c.sort_title))
    return found[:CANDIDATES_PER_LIST]


def trigram_list(candidates: Sequence[Candidate]) -> list[Candidate]:
    found = [c for c in candidates if c.trigram >= TRIGRAM_MIN]
    found.sort(key=lambda c: (-c.trigram, *_newest_first(c)))
    return found[:CANDIDATES_PER_LIST]


def words_list(candidates: Sequence[Candidate]) -> list[Candidate]:
    found = [c for c in candidates if c.words is not None]
    found.sort(key=lambda c: (-c.words, *_newest_first(c)))
    return found[:CANDIDATES_PER_LIST]


def meaning_list(
    candidates: Sequence[Candidate], *, min_similarity: float
) -> list[Candidate]:
    """Nearest first. Cosine distance is 1 - similarity, so a title is kept
    when its distance is at most 1 - min_similarity."""
    found = [
        c
        for c in candidates
        if c.distance is not None and c.distance <= 1.0 - min_similarity
    ]
    found.sort(key=lambda c: (c.distance, *_newest_first(c)))
    return found[:CANDIDATES_PER_LIST]


def rrf(lists: Sequence[Sequence[UUID]], k: int = RRF_K) -> dict[UUID, float]:
    """Reciprocal Rank Fusion: each list gives the title in place r (from 1)
    1 / (k + r), and a title's score is the sum over the lists it is in."""
    scores: dict[UUID, float] = {}
    for ranked in lists:
        for place, edition_id in enumerate(ranked, start=1):
            scores[edition_id] = scores.get(edition_id, 0.0) + 1.0 / (k + place)
    return scores


def rank(
    candidates: Sequence[Candidate],
    *,
    mode: str,
    has_vector: bool,
    min_similarity: float = 0.0,
) -> list[Candidate]:
    """The whole answer, best first: the exact tier, then by fused score."""
    if mode not in MODES:
        raise ValueError(f"Unknown search mode {mode!r}")
    if mode != "lexical" and not has_vector:
        mode = "lexical"
    lists: list[list[Candidate]] = []
    if mode in ("lexical", "hybrid"):
        lists += [
            contains_list(candidates),
            trigram_list(candidates),
            words_list(candidates),
        ]
    if mode in ("semantic", "hybrid"):
        lists.append(meaning_list(candidates, min_similarity=min_similarity))

    exact = sorted(
        (c for c in candidates if c.exact is not None),
        key=lambda c: (c.exact, *_newest_first(c)),
    )
    scores = rrf([[c.id for c in ranked] for ranked in lists])
    by_id = {c.id: c for c in candidates}
    exact_ids = {c.id for c in exact}
    rest = sorted(
        (by_id[i] for i in scores if i not in exact_ids),
        key=lambda c: (-scores[c.id], *_newest_first(c)),
    )
    return exact + rest


def search_editions(
    conn: psycopg.Connection,
    query: str,
    *,
    limit: int,
    offset: int,
    mode: str = "hybrid",
    vector: QueryVector | None = None,
    min_similarity: float = 0.0,
    **filters,
) -> list[EditionSummary]:
    """One page of the ranked answer."""
    candidates = read_candidates(
        conn,
        query,
        vector=vector if mode != "lexical" else None,
        min_similarity=min_similarity,
        **filters,
    )
    ranked = rank(
        candidates,
        mode=mode,
        has_vector=vector is not None,
        min_similarity=min_similarity,
    )
    return [c.summary for c in ranked[offset : offset + limit]]


# --- What the API holds ----------------------------------------------------------


def read_names(conn: psycopg.Connection) -> set[str]:
    """Every name the exact tier matches, normalised as it compares them:
    published titles (shown, TMDB and original) and their VJs' names, with
    and without "VJ"."""
    rows = conn.execute(
        f"""
        select {_TITLE}, s.title, s.original_title, v.name
        from public.editions e
        join public.sources s on s.id = e.source_id
        left join public.vjs v on v.id = e.vj_id
        """
    ).fetchall()
    names: set[str] = set()
    for shown, source, original, vj in rows:
        for text in (shown, source, original):
            names |= name_forms(text)
        names |= name_forms(vj, vj=True)
    return names


def circuit_event(change: str) -> None:
    """ai_search.circuit_opened (a warning: search is answering without AI
    for a minute) or ai_search.circuit_closed."""
    level = logging.WARNING if change == "opened" else logging.INFO
    audit.event(f"ai_search.circuit_{change}", level=level)


# Why a search got, or didn't get, a vector. Counted, and logged by code in
# Phase 7. Only "embedded" is paid for.
OUTCOMES = (
    "embedded",  # OpenAI was asked, and answered
    "cached",  # the same query was embedded in the last 24 hours
    "shared",  # the same query was being embedded at that moment
    "failed",  # OpenAI was asked and failed, or a shared call did
    "budget",  # the daily or monthly budget is spent; not sent
    "circuit_open",  # OpenAI failed recently; not asked
    "title",  # the query is a title or VJ name; the exact tier answers
    "personal",  # an email or a long number; never sent
    "short",  # shorter than VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH
    "lexical",  # lexical mode, or no provider
)


@dataclass(frozen=True)
class Lookup:
    vector: QueryVector | None
    outcome: str


class Searcher:
    """Search's settings, its embedding provider and Phase 5's guards, held
    by the API while VELORAUG_SEMANTIC_SEARCH_ENABLED is on.

    lookup is called before a database connection is taken, so no
    connection waits on OpenAI. A query that isn't embedded, for any reason,
    gets no vector, and the search answers as lexical does.
    """

    def __init__(
        self,
        provider: EmbeddingProvider | None,
        *,
        mode: str = "hybrid",
        min_length: int = 4,
        min_similarity: float = 0.25,
        cache_size: int = 2000,
        names: Callable[[], Iterable[str]] | None = None,
        breaker: CircuitBreaker | None = None,
        cache: QueryCache | None = None,
        shared_wait_seconds: float = 2.0,
    ) -> None:
        if mode not in MODES:
            raise ValueError(f"Unknown search mode {mode!r}")
        self.provider = provider
        self.mode = mode
        self.min_length = min_length
        self.min_similarity = min_similarity
        self.cache = cache if cache is not None else QueryCache(cache_size)
        self.breaker = breaker or CircuitBreaker(on_change=circuit_event)
        self.names = NameBook(names) if names is not None else None
        self.in_flight = InFlight()
        self.shared_wait_seconds = shared_wait_seconds
        self.outcomes: Counter = Counter()
        self._count_lock = threading.Lock()

    def __repr__(self) -> str:
        return f"Searcher(mode={self.mode!r}, provider={self.provider!r})"

    def query_vector(self, query: str) -> QueryVector | None:
        return self.lookup(query).vector

    def lookup(self, query: str) -> Lookup:
        found = self._lookup(query)
        with self._count_lock:
            self.outcomes[found.outcome] += 1
        return found

    def _lookup(self, query: str) -> Lookup:
        provider = self.provider
        if self.mode == "lexical" or provider is None:
            return Lookup(None, "lexical")
        if looks_personal(query):
            return Lookup(None, "personal")
        text = normalise_query(query)
        if len(text) < self.min_length:
            return Lookup(None, "short")
        if self.names is not None and text in self.names:
            return Lookup(None, "title")
        key = cache_key(provider.model, provider.dimensions, text)
        cached = self.cache.get(key)
        if cached is not None:
            return Lookup(cached, "cached")
        if not self.breaker.allow():
            return Lookup(None, "circuit_open")
        call, leader = self.in_flight.join(key)
        if not leader:
            # The breaker's half-open trial is the leader's, never ours.
            call.done.wait(self.shared_wait_seconds)
            if call.result is None:
                return Lookup(None, "failed")
            return Lookup(call.result, "shared")
        vector, code = None, "failed"
        try:
            vector, code = self._embed(provider, text)
        finally:
            self.in_flight.finish(key, call, vector)
        if vector is None:
            return Lookup(None, code)
        self.cache.put(key, vector)
        return Lookup(vector, "embedded")

    def _embed(
        self, provider: EmbeddingProvider, text: str
    ) -> tuple[QueryVector | None, str]:
        """The vector, or None and the outcome to report."""
        try:
            result = provider.embed_query(text)
        except EmbeddingError as error:
            if error.code in NOT_PROVIDER_FAULTS:
                # Says nothing about OpenAI's health: no verdict either way.
                self.breaker.release()
            else:
                self.breaker.failure()
            if error.code == "budget":
                # Expected once the budget is spent: the ledger logs it once
                # a day as ai_budget.exhausted.
                return None, "budget"
            # The code only: never the query, never the provider's message.
            logger.warning("Search fell back to lexical: %s", error.code)
            return None, "failed"
        except Exception:
            self.breaker.failure()
            logger.error("Search's embedding failed unexpectedly")
            return None, "failed"
        self.breaker.success()
        vector = QueryVector(
            as_float32(result.vectors[0]), result.model, result.dimensions
        )
        return vector, "embedded"

    def search(
        self,
        conn: psycopg.Connection,
        query: str,
        *,
        limit: int,
        offset: int,
        vector: QueryVector | None = None,
        **filters,
    ) -> list[EditionSummary]:
        return search_editions(
            conn,
            query,
            limit=limit,
            offset=offset,
            mode=self.mode,
            vector=vector,
            min_similarity=self.min_similarity,
            **filters,
        )
