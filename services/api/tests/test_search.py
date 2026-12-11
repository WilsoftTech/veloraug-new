"""Hybrid search: Phase 4 of docs/ai-search/.

Every test uses MockEmbeddings: nothing is sent to OpenAI. The mock's
vectors come from words, not meaning, so these tests prove the ranking,
the fallbacks and who can see what, not search quality. Phase 10 measures
quality with real embeddings.
"""

# The owner fixture comes from test_admin; ruff reads each use of it as a
# parameter as redefining the import.
# ruff: noqa: F811

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app import editions
from app.catalogue import SERVE_FOR
from app.config import Settings
from app.db import Database
from app.embeddings import EmbeddingError, MockEmbeddings
from app.main import create_app
from app.query_vectors import as_float32
from app.search import (
    EXACT_TITLE,
    EXACT_VJ,
    RRF_K,
    Candidate,
    QueryVector,
    Searcher,
    rank,
    rrf,
    search_editions,
)
from app.search_index import Indexer
from app.viewer import EditionSummary
from tests.db_support import needs_database
from tests.test_admin import owner  # noqa: F401
from tests.test_categories import clean_categories, tag  # noqa: F401
from tests.test_discovery import title
from tests.test_viewer import vj

# --- Ranking, without a database -------------------------------------------------

BASE = datetime(2026, 12, 1, tzinfo=UTC)


def candidate(n: int, *, days_ago: int = 0, **seen) -> Candidate:
    values = dict(
        exact=None,
        contains=False,
        starts=False,
        sort_title=f"title {n}",
        trigram=0.0,
        words=None,
        distance=None,
    )
    values.update(seen)
    summary = EditionSummary(
        uuid.UUID(int=n),
        "movie",
        f"Title {n}",
        2020,
        None,
        None,
        None,
        "lg",
        "Luganda",
        False,
    )
    return Candidate(
        summary=summary, published_at=BASE - timedelta(days=days_ago), **values
    )


def ids(ranked) -> list[int]:
    return [c.id.int for c in ranked]


def test_rrf_adds_one_over_k_plus_place():
    a, b, c = uuid.UUID(int=1), uuid.UUID(int=2), uuid.UUID(int=3)
    scores = rrf([[a, b], [b, c]])
    assert scores[a] == pytest.approx(1 / (RRF_K + 1))
    assert scores[b] == pytest.approx(1 / (RRF_K + 2) + 1 / (RRF_K + 1))
    assert scores[c] == pytest.approx(1 / (RRF_K + 2))


def test_a_title_in_two_lists_beats_one_first_in_one():
    ranked = rank(
        [
            candidate(1, contains=True, starts=True, sort_title="a"),
            candidate(2, contains=True, sort_title="b", words=0.5),
        ],
        mode="lexical",
        has_vector=False,
    )
    assert ids(ranked) == [2, 1]


def test_exact_matches_come_first_titles_before_vjs():
    ranked = rank(
        [
            candidate(1, contains=True, starts=True, trigram=1.0, words=0.9),
            candidate(2, exact=EXACT_VJ),
            candidate(3, exact=EXACT_TITLE),
        ],
        mode="lexical",
        has_vector=False,
    )
    assert ids(ranked) == [3, 2, 1]


def test_ties_go_to_the_newest_then_the_id():
    ranked = rank(
        [
            candidate(1, words=0.5, days_ago=5),
            candidate(3, words=0.5, days_ago=1),
            candidate(2, words=0.5, days_ago=1),
        ],
        mode="lexical",
        has_vector=False,
    )
    assert ids(ranked) == [2, 3, 1]


def test_each_mode_uses_its_lists():
    found = [
        candidate(1, contains=True, starts=True),
        candidate(2, distance=0.2),
    ]
    assert ids(rank(found, mode="lexical", has_vector=True)) == [1]
    assert ids(rank(found, mode="semantic", has_vector=True)) == [2]
    assert set(ids(rank(found, mode="hybrid", has_vector=True))) == {1, 2}


def test_without_a_vector_semantic_and_hybrid_answer_as_lexical():
    found = [candidate(1, contains=True), candidate(2, distance=0.2)]
    for mode in ("semantic", "hybrid"):
        assert ids(rank(found, mode=mode, has_vector=False)) == [1]


def test_titles_too_far_in_meaning_are_left_out():
    found = [candidate(1, distance=0.5), candidate(2, distance=0.9)]
    assert ids(rank(found, mode="semantic", has_vector=True, min_similarity=0.3)) == [1]


def test_an_unknown_mode_is_refused():
    with pytest.raises(ValueError):
        rank([], mode="magic", has_vector=False)
    with pytest.raises(ValueError):
        Searcher(None, mode="magic")


# --- The query's vector ------------------------------------------------------------


def test_short_queries_and_lexical_mode_ask_nothing():
    mock = MockEmbeddings()
    assert Searcher(mock, mode="hybrid", min_length=4).query_vector("abc") is None
    assert Searcher(mock, mode="lexical").query_vector("prison escape") is None
    assert Searcher(None, mode="hybrid").query_vector("prison escape") is None
    assert mock.calls == []


def test_a_query_is_embedded_once():
    mock = MockEmbeddings()
    vector = Searcher(mock).query_vector("prison escape")
    assert mock.calls == [("query", 1)]
    assert vector == QueryVector(
        as_float32(mock.vector("prison escape")), "mock-embedding", 64
    )


@pytest.mark.parametrize("code", ["timeout", "unreachable", "rate_limited", "refused"])
def test_a_failed_embedding_gives_none_and_never_logs_the_query(code, caplog):
    mock = MockEmbeddings(failures=[EmbeddingError(code)])
    assert Searcher(mock).query_vector("my secret search") is None
    assert "my secret search" not in caplog.text
    assert code in caplog.text


# --- Against a database -------------------------------------------------------------

# Enough room that a whole document's words rarely share a position.
DIMS = 512


def mock(**options) -> MockEmbeddings:
    return MockEmbeddings(dimensions=DIMS, **options)


@pytest.fixture
def database(app_url):
    db = Database(app_url)
    db.open()
    yield db
    db.close()


@pytest.fixture
def films(owner, clean_categories, database):
    """Published films and a series, indexed with MockEmbeddings; a title
    hidden after it was indexed, a stale TMDB title, and a draft."""
    owner.execute("delete from public.search_documents")
    junior, emmy = vj(owner, "VJ Junior"), vj(owner, "VJ Emmy")
    made = {
        "prison": title(owner, "Prison Break Out", vj_id=junior, days_ago=3),
        "fast": title(owner, "Fast X", vj_id=junior, days_ago=2),
        "spider": title(owner, "Spider-Man", vj_id=junior, days_ago=4),
        "kabaka": title(owner, "Kabaka", vj_id=emmy, kind="series", days_ago=1),
        "hidden": title(owner, "Hidden Treasure", vj_id=emmy, days_ago=5),
        "stale": title(owner, "Stale Treasure", vj_id=emmy, days_ago=6),
    }
    overviews = {
        "prison": "Two brothers escape from a jail in the desert.",
        "fast": "Dom Toretto and his family race cars across Rome.",
        "spider": "A teenager bitten by a spider fights crime in New York.",
        "kabaka": "A king rules his kingdom through war and betrayal.",
        "hidden": "Pirates hunt for buried treasure on an island.",
        "stale": "Pirates hunt for buried treasure on an island.",
    }
    for key, text in overviews.items():
        owner.execute(
            "update public.sources set overview = %s where id = "
            "(select source_id from public.editions where id = %s)",
            (text, made[key]),
        )
    tag(owner, made["kabaka"], "Kids")
    Indexer(database, mock()).run_once()
    # Hidden after it was indexed: its row, vector and all, stays.
    owner.execute(
        "update public.editions set status = 'hidden' where id = %s", (made["hidden"],)
    )
    # A TMDB title whose copy is too old to show.
    owner.execute(
        "update public.sources set details_from = 'tmdb', tmdb_id = 990001, "
        "fetched_at = now() - %s - interval '1 day' "
        "where id = (select source_id from public.editions where id = %s)",
        (SERVE_FOR, made["stale"]),
    )
    draft = editions.create_draft(owner, kind="movie", title="Secret Treasure")
    made["draft"] = draft.edition_id
    yield made
    owner.execute("delete from public.search_documents")


def search(database, query, *, mode="hybrid", vector=True, min_similarity=0.1, **rest):
    provider = mock()
    qv = None
    if vector:
        qv = QueryVector(provider.vector(query), provider.model, provider.dimensions)
    with database.anonymous() as conn:
        found = search_editions(
            conn,
            query,
            limit=rest.pop("limit", 50),
            offset=rest.pop("offset", 0),
            mode=mode,
            vector=qv,
            min_similarity=min_similarity,
            **rest,
        )
    return [s.title for s in found]


MODES = ("lexical", "semantic", "hybrid")


@needs_database
@pytest.mark.parametrize("mode", MODES)
def test_an_exact_title_comes_first_in_every_mode(database, films, mode):
    for query, expected in (
        ("kabaka", "Kabaka"),
        ("FAST X", "Fast X"),
        ("spider man", "Spider-Man"),
    ):
        assert search(database, query, mode=mode)[0] == expected


@needs_database
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("query", ["VJ Emmy", "emmy", "vj-emmy"])
def test_a_vjs_name_puts_their_titles_first(database, films, mode, query):
    assert search(database, query, mode=mode)[:1] == ["Kabaka"]


@needs_database
def test_typos_are_forgiven(database, films):
    """Dropped letters and missing hyphens, not letters swapped in a short
    word: "fsat" shares too few trigrams with "fast" (0.29)."""
    for query, expected in (
        ("prisn break", "Prison Break Out"),
        ("spiderman", "Spider-Man"),
        ("kabak", "Kabaka"),
    ):
        assert expected in search(database, query, mode="lexical", vector=False)
    assert search(database, "fsat x", mode="lexical", vector=False) == []


@needs_database
def test_synopsis_words_are_found_with_stemming(database, films):
    found = search(database, "brothers escaping", mode="lexical")
    assert found[0] == "Prison Break Out"


@needs_database
def test_categories_and_genres_are_searched(database, films):
    assert search(database, "kids", mode="lexical") == ["Kabaka"]


@needs_database
def test_meaning_finds_titles_without_a_shared_title_word(database, films):
    found = search(database, "brothers jail desert", mode="semantic")
    assert found[0] == "Prison Break Out"


@needs_database
def test_an_unmatched_query_finds_nothing(database, films):
    for mode in MODES:
        assert search(database, "zzqx", mode=mode, min_similarity=0.5) == []


@needs_database
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize(
    "query",
    [
        "treasure",
        "pirates buried treasure island",
        "Hidden Treasure",
        "Stale Treasure",
        "Secret Treasure",
        "secret",
    ],
)
def test_hidden_stale_and_draft_titles_never_appear(
    owner, database, films, mode, query
):
    # Not vacuous: the hidden title's vector is still stored.
    (indexed,) = owner.execute(
        "select count(*) from public.search_documents "
        "where edition_id = %s and status = 'indexed'",
        (films["hidden"],),
    ).fetchone()
    assert indexed == 1
    found = search(database, query, mode=mode, min_similarity=0.0)
    assert not {"Hidden Treasure", "Stale Treasure", "Secret Treasure"} & set(found)


@needs_database
def test_filters_apply_to_every_list(database, films):
    assert search(database, "a", mode="hybrid", kind="series", min_similarity=0.0) == [
        "Kabaka"
    ]
    found = search(database, "escape", mode="hybrid", vj="vj-emmy", min_similarity=0.0)
    assert "Prison Break Out" not in found


@needs_database
def test_pages_never_repeat_or_skip(database, films):
    whole = search(
        database, "brothers family teenager king", mode="hybrid", min_similarity=0.0
    )
    assert len(whole) >= 3
    paged = []
    for offset in range(0, len(whole), 2):
        paged += search(
            database,
            "brothers family teenager king",
            mode="hybrid",
            min_similarity=0.0,
            limit=2,
            offset=offset,
        )
    assert paged == whole


@needs_database
def test_rows_of_another_model_or_length_are_ignored(owner, database, films):
    owner.execute(
        "update public.search_documents set model = 'other-model', dimensions = 64, "
        "embedding = %s::vector where edition_id = %s",
        ("[" + ",".join(["1"] * 64) + "]", films["prison"]),
    )
    found = search(database, "brothers jail desert", mode="semantic")
    assert "Prison Break Out" not in found


@needs_database
@pytest.mark.parametrize(
    "query", ["50% off", "a_b", "it's", "back\\slash", "a & b | !c:*", "(()", "'; drop"]
)
def test_any_characters_are_safe(database, films, query):
    for mode in MODES:
        search(database, query, mode=mode)


# --- Through the API ------------------------------------------------------------------


def client(app_url, **settings):
    mock = settings.pop("mock", None)
    app = create_app(Settings(**settings), database=Database(app_url), embeddings=mock)
    return app, TestClient(app)


def titles(api, **params):
    response = api.get("/api/v1/editions", params=params)
    assert response.status_code == 200, response.text
    return [card["title"] for card in response.json()["editions"]]


def test_search_is_as_before_by_default():
    assert create_app(Settings()).state.searcher is None


def test_lexical_search_needs_no_key():
    app = create_app(
        Settings(semantic_search_enabled=True, semantic_search_mode="lexical")
    )
    assert app.state.searcher is not None and app.state.searcher.provider is None


def test_semantic_search_needs_a_key():
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        Settings(semantic_search_enabled=True)


@needs_database
def test_the_legacy_search_misses_what_hybrid_finds(app_url, films):
    _, legacy = client(app_url)
    with legacy:
        assert titles(legacy, q="brothers escaping") == []
    mock = MockEmbeddings(dimensions=DIMS)
    _, api = client(
        app_url,
        semantic_search_enabled=True,
        openai_api_key="sk-test-not-a-real-key",
        openai_embedding_dimensions=DIMS,
        semantic_search_min_similarity=0.1,
        mock=mock,
    )
    with api:
        assert titles(api, q="brothers escaping")[0] == "Prison Break Out"
    assert mock.calls == [("query", 1)]


@needs_database
def test_the_answer_keeps_its_shape(app_url, films):
    _, legacy = client(app_url)
    with legacy:
        before = legacy.get("/api/v1/editions", params={"q": "fast"}).json()
    _, api = client(
        app_url, semantic_search_enabled=True, semantic_search_mode="lexical"
    )
    with api:
        after = api.get("/api/v1/editions", params={"q": "fast"}).json()
    assert after.keys() == before.keys()
    assert after["editions"][0] == before["editions"][0]


@needs_database
def test_a_provider_failure_still_answers(app_url, films):
    mock = MockEmbeddings(dimensions=DIMS, failures=[EmbeddingError("timeout")])
    _, api = client(
        app_url,
        semantic_search_enabled=True,
        openai_api_key="sk-test-not-a-real-key",
        openai_embedding_dimensions=DIMS,
        mock=mock,
    )
    with api:
        assert titles(api, q="brothers escaping")[0] == "Prison Break Out"


@needs_database
def test_browsing_without_a_query_asks_nothing(app_url, films):
    mock = MockEmbeddings(dimensions=DIMS)
    _, api = client(
        app_url,
        semantic_search_enabled=True,
        openai_api_key="sk-test-not-a-real-key",
        openai_embedding_dimensions=DIMS,
        mock=mock,
    )
    with api:
        assert len(titles(api)) == 4
        titles(api, q="fa")
    assert mock.calls == []
