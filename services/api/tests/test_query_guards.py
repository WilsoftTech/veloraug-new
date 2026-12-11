"""The guards in front of a query's embedding: Phase 5 of docs/ai-search/.

Every test uses MockEmbeddings, and clocks are fakes: nothing is sent to
OpenAI and nothing sleeps longer than a thread switch.
"""

# The owner fixture comes from test_admin; ruff reads each use of it as a
# parameter as redefining the import.
# ruff: noqa: F811

import threading

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import Database
from app.embeddings import EmbeddingError, MockEmbeddings
from app.main import create_app
from app.query_vectors import (
    CircuitBreaker,
    NameBook,
    QueryCache,
    QueryVector,
    as_float32,
    cache_key,
    looks_personal,
    name_forms,
    normalise_name,
    normalise_query,
)
from app.search import OUTCOMES, Searcher, read_names
from tests.db_support import needs_database
from tests.test_admin import owner  # noqa: F401
from tests.test_categories import clean_categories  # noqa: F401
from tests.test_search import DIMS, database, films  # noqa: F401


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def qv(n: float = 1.0) -> QueryVector:
    return QueryVector([n, 0.0], "m", 2)


# --- Personal details ----


@pytest.mark.parametrize(
    "query",
    [
        "someone@example.com",
        "films for jane.doe@mail.co.ug",
        "0772123456",
        "0772 123 456",
        "+256 (772) 123-456",
        "256-772-123-456",
        "CM90012345678ABC",
        "my number is 0 7 7 2 1 2 3 4 5 6",
    ],
)
def test_emails_and_long_numbers_are_personal(query):
    assert looks_personal(query)


@pytest.mark.parametrize(
    "query",
    ["1917", "fast x 2023", "top 10 action", "2012", "ocean's 11", "rrr", "@vj", "a@b"],
)
def test_titles_and_years_arent_personal(query):
    assert not looks_personal(query)


# --- Normalising ----


def test_queries_are_case_folded_and_spaces_collapsed():
    assert normalise_query("  Prison\tBREAK  ") == "prison break"
    assert normalise_query("ＦＡＳＴ Ｘ") == "fast x"  # full-width letters
    assert normalise_query("Straße") == "strasse"


def test_names_match_the_exact_tiers_rule():
    assert normalise_name("Spider-Man: No Way Home") == "spider man no way home"
    assert normalise_name("under_score") == "under score"
    assert name_forms("VJ Emmy", vj=True) == {"vj emmy", "emmy"}
    assert name_forms(None) == set()


# --- The cache ----


def test_the_cache_forgets_the_least_recently_used():
    cache = QueryCache(2)
    cache.put(b"a", qv(1))
    cache.put(b"b", qv(2))
    assert cache.get(b"a") == qv(1)  # a is now the most recent
    cache.put(b"c", qv(3))
    assert cache.get(b"b") is None
    assert cache.get(b"a") == qv(1) and cache.get(b"c") == qv(3)


def test_the_cache_forgets_after_its_ttl():
    clock = Clock()
    cache = QueryCache(10, ttl_seconds=60, clock=clock)
    cache.put(b"a", qv())
    clock.now += 60
    assert cache.get(b"a") == qv()
    clock.now += 1
    assert cache.get(b"a") is None
    assert len(cache) == 0


def test_the_cache_keeps_vectors_packed():
    cache = QueryCache(1)
    cache.put(b"a", QueryVector([0.1] * 1536, "m", 1536))
    stored = cache._items[b"a"][3]
    assert stored.itemsize == 4 and len(stored) == 1536
    assert cache.get(b"a") == QueryVector(as_float32([0.1] * 1536), "m", 1536)


def test_size_zero_keeps_nothing():
    cache = QueryCache(0)
    cache.put(b"a", qv())
    assert cache.get(b"a") is None


def test_the_key_holds_no_text_and_depends_on_the_model():
    key = cache_key("m", 64, "prison break")
    assert len(key) == 32 and b"prison" not in key
    assert key != cache_key("m", 128, "prison break")
    assert key != cache_key("n", 64, "prison break")


# --- The circuit breaker ----


def test_five_failures_in_a_minute_open_the_circuit():
    clock = Clock()
    breaker = CircuitBreaker(clock=clock)
    for _ in range(4):
        breaker.failure()
        clock.now += 1
    assert breaker.allow() and breaker.state == "closed"
    breaker.failure()
    assert breaker.state == "open" and not breaker.allow()


def test_failures_spread_out_dont_open_it():
    clock = Clock()
    breaker = CircuitBreaker(clock=clock)
    for _ in range(10):
        breaker.failure()
        clock.now += 20
    assert breaker.state == "closed"


def test_a_success_resets_the_count():
    breaker = CircuitBreaker()
    for _ in range(4):
        breaker.failure()
    breaker.success()
    breaker.failure()
    assert breaker.state == "closed"


def test_after_a_minute_one_trial_goes_through():
    clock = Clock()
    breaker = CircuitBreaker(clock=clock)
    for _ in range(5):
        breaker.failure()
    clock.now += 60
    assert breaker.state == "half_open"
    assert breaker.allow()
    assert not breaker.allow()  # only one trial at a time
    breaker.success()
    assert breaker.state == "closed" and breaker.allow()


def test_a_failed_trial_opens_it_again():
    clock = Clock()
    breaker = CircuitBreaker(clock=clock)
    for _ in range(5):
        breaker.failure()
    clock.now += 60
    assert breaker.allow()
    breaker.failure()
    assert breaker.state == "open"
    clock.now += 59
    assert not breaker.allow()
    clock.now += 1
    assert breaker.allow()


# --- The names, for the title bypass ----


def test_the_name_book_reads_again_after_its_ttl():
    clock = Clock()
    loads = []

    def load():
        loads.append(1)
        return {"fast x"} if len(loads) == 1 else {"kabaka"}

    book = NameBook(load, ttl_seconds=300, clock=clock)
    assert "Fast X" in book and "Fast-X" in book
    assert "kabaka" not in book
    clock.now += 301
    assert "kabaka" in book
    assert len(loads) == 2


def test_a_failing_name_book_bypasses_nothing_and_isnt_asked_each_time():
    calls = []

    def load():
        calls.append(1)
        raise RuntimeError("database down")

    book = NameBook(load)
    assert "fast x" not in book
    assert "fast x" not in book
    assert len(calls) == 1


# --- The searcher, in order ----


def searcher(mock=None, **options) -> Searcher:
    return Searcher(mock or MockEmbeddings(), min_length=4, **options)


def test_a_personal_query_is_never_sent():
    mock = MockEmbeddings()
    found = searcher(mock).lookup("films for jane@example.com")
    assert (found.vector, found.outcome) == (None, "personal")
    assert mock.calls == []


def test_a_title_or_vj_name_is_not_embedded():
    mock = MockEmbeddings()
    s = searcher(mock, names=lambda: {"prison break out", "emmy", "vj emmy"})
    assert s.lookup("Prison Break Out").outcome == "title"
    assert s.lookup("VJ Emmy").outcome == "title"
    assert s.lookup("prison break").outcome == "embedded"
    assert mock.calls == [("query", 1)]


def test_the_same_query_is_embedded_once_and_cached():
    mock = MockEmbeddings()
    s = searcher(mock)
    first = s.lookup("Prison  Escape")
    second = s.lookup("prison escape")
    assert (first.outcome, second.outcome) == ("embedded", "cached")
    assert (
        first.vector
        == second.vector
        == QueryVector(
            as_float32(mock.vector("prison escape")), mock.model, mock.dimensions
        )
    )
    assert mock.calls == [("query", 1)]


def test_cache_size_zero_asks_every_time():
    mock = MockEmbeddings()
    s = searcher(mock, cache_size=0)
    s.lookup("prison escape")
    s.lookup("prison escape")
    assert mock.calls == [("query", 1), ("query", 1)]


def test_failures_arent_cached():
    mock = MockEmbeddings(failures=[EmbeddingError("timeout")])
    s = searcher(mock)
    assert s.lookup("prison escape").outcome == "failed"
    assert s.lookup("prison escape").outcome == "embedded"


def test_an_outage_opens_the_circuit_and_stops_asking():
    mock = MockEmbeddings(failures=[EmbeddingError("timeout")] * 10)
    s = searcher(mock)
    outcomes = [s.lookup(f"query number {i}").outcome for i in range(8)]
    assert outcomes == ["failed"] * 5 + ["circuit_open"] * 3
    assert len(mock.calls) == 5


def test_budget_refusals_dont_open_the_circuit():
    mock = MockEmbeddings(failures=[EmbeddingError("budget")] * 10)
    s = searcher(mock)
    for i in range(8):
        s.lookup(f"query number {i}")
    assert s.breaker.state == "closed"
    assert len(mock.calls) == 8


def test_an_unexpected_error_falls_back_too():
    class Broken(MockEmbeddings):
        def embed_query(self, text):
            raise RuntimeError("bug")

    s = searcher(Broken())
    assert s.lookup("prison escape").outcome == "failed"
    assert len(s.in_flight) == 0


def test_outcomes_are_counted():
    s = searcher(names=lambda: {"kabaka"})
    for query in ("kabaka", "abc", "a@b.co", "prison escape", "prison escape"):
        s.lookup(query)
    assert dict(s.outcomes) == {
        "title": 1,
        "short": 1,
        "personal": 1,
        "embedded": 1,
        "cached": 1,
    }
    assert set(s.outcomes) <= set(OUTCOMES)
    assert searcher(None, mode="lexical").lookup("prison").outcome == "lexical"


# --- Identical requests at the same time ----


class Slow(MockEmbeddings):
    """Waits until released, so several searches overlap."""

    def __init__(self, *, fail: bool = False, **options) -> None:
        super().__init__(**options)
        self.release = threading.Event()
        self.started = threading.Event()
        self.fail = fail

    def embed_query(self, text):
        self.started.set()
        self.release.wait(5)
        if self.fail:
            with self._lock:
                self.calls.append(("query", 1))
            raise EmbeddingError("timeout")
        return super().embed_query(text)


def overlap(s: Searcher, slow: Slow, followers: int = 3) -> list[str]:
    outcomes: list[str] = []
    lock = threading.Lock()

    def run():
        found = s.lookup("prison escape")
        with lock:
            outcomes.append(found.outcome)

    # Count followers joining the leader's call, so the leader is released
    # only once all of them are waiting on it.
    joined = threading.Semaphore(0)
    join = s.in_flight.join

    def counting_join(key):
        call, leads = join(key)
        if not leads:
            joined.release()
        return call, leads

    s.in_flight.join = counting_join
    leader = threading.Thread(target=run)
    leader.start()
    assert slow.started.wait(5)
    others = [threading.Thread(target=run) for _ in range(followers)]
    for thread in others:
        thread.start()
    for _ in range(followers):
        assert joined.acquire(timeout=5)
    slow.release.set()
    for thread in [leader, *others]:
        thread.join(5)
    return sorted(outcomes)


def test_identical_searches_at_once_share_one_request():
    slow = Slow()
    s = searcher(slow)
    assert overlap(s, slow) == ["embedded", "shared", "shared", "shared"]
    assert slow.calls == [("query", 1)]
    assert len(s.in_flight) == 0


def test_when_the_shared_request_fails_everyone_falls_back():
    slow = Slow(fail=True)
    s = searcher(slow)
    assert overlap(s, slow) == ["failed"] * 4
    assert len(slow.calls) == 1


# --- Against a database ----


@needs_database
def test_names_are_published_titles_and_vjs_only(app_url, films):
    db = Database(app_url)
    db.open()
    try:
        with db.anonymous() as conn:
            names = read_names(conn)
    finally:
        db.close()
    assert {"prison break out", "spider man", "kabaka", "vj emmy", "emmy"} <= names
    # Hidden, draft: not published, so not readable. The stale TMDB title is
    # published, so it is a name: the exact tier still hides it.
    assert "hidden treasure" not in names
    assert "secret treasure" not in names


@needs_database
def test_the_api_skips_openai_for_titles_and_repeats(app_url, films):
    mock = MockEmbeddings(dimensions=DIMS)
    settings = Settings(
        semantic_search_enabled=True,
        openai_api_key="sk-test-not-a-real-key",
        openai_embedding_dimensions=DIMS,
        semantic_search_min_similarity=0.1,
    )
    app = create_app(settings, database=Database(app_url), embeddings=mock)
    with TestClient(app) as api:
        for q in ("Kabaka", "brothers escaping", "Brothers  Escaping", "me@x.com"):
            response = api.get("/api/v1/editions", params={"q": q})
            assert response.status_code == 200
        first = api.get("/api/v1/editions", params={"q": "Kabaka"}).json()
    assert first["editions"][0]["title"] == "Kabaka"
    assert mock.calls == [("query", 1)]
    assert app.state.searcher.outcomes == {
        "title": 2,
        "embedded": 1,
        "cached": 1,
        "personal": 1,
    }
