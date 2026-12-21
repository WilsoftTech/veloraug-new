"""Search's contract, request IDs and events: Phase 7 of docs/ai-search/.

The contract tests prove that turning AI search on, in any mode, changes
which titles come back and their order, and nothing else: the same
parameters, the same validation, the same answer's shape. Old Android
builds depend on this.
"""

# The owner fixture comes from test_admin; ruff reads each use of it as a
# parameter as redefining the import.
# ruff: noqa: F811

import json
import logging

import pytest
from fastapi.testclient import TestClient

from app import audit, request_ids, viewer
from app.config import Settings
from app.db import Database
from app.embeddings import EmbeddingError, MockEmbeddings
from app.main import create_app
from app.query_vectors import CircuitBreaker
from app.search import MODES, OUTCOMES, Searcher
from app.viewer_routes import EditionCard, EditionPage
from tests.db_support import needs_database
from tests.test_admin import owner  # noqa: F401
from tests.test_categories import clean_categories  # noqa: F401
from tests.test_search import DIMS, database, films  # noqa: F401

KEY = "sk-test-not-a-real-key"


def settings_for(mode: str | None) -> Settings:
    if mode is None:
        return Settings()
    return Settings(
        semantic_search_enabled=True,
        semantic_search_mode=mode,
        openai_api_key=KEY,
        openai_embedding_dimensions=DIMS,
        semantic_search_min_similarity=0.1,
    )


def make_app(app_url=None, mode=None, mock=None):
    database = Database(app_url) if app_url else None
    return create_app(settings_for(mode), database=database, embeddings=mock)


def events(caplog, name):
    return [
        json.loads(r.getMessage())
        for r in caplog.records
        if r.name == "veloraug.audit" and f'"event":"{name}"' in r.getMessage()
    ]


# --- The contract ----


def editions_schema(app) -> dict:
    spec = app.openapi()
    return {
        "path": spec["paths"]["/api/v1/editions"],
        "page": spec["components"]["schemas"]["EditionPage"],
        "card": spec["components"]["schemas"]["EditionCard"],
    }


@pytest.mark.parametrize("mode", MODES)
def test_the_published_contract_is_the_same_in_every_mode(mode):
    before = editions_schema(create_app(Settings()))
    after = editions_schema(
        create_app(settings_for(mode), database=Database("postgresql://x/none"))
    )
    assert after == before


@needs_database
@pytest.mark.parametrize("mode", [None, *MODES])
@pytest.mark.parametrize(
    "params",
    [
        {"q": "a"},  # too short
        {"q": "x" * 81},  # too long
        {"q": "fast", "limit": 0},
        {"q": "fast", "limit": 51},
        {"q": "fast", "offset": -1},
        {"q": "fast", "offset": 10_001},
        {"q": "fast", "kind": "film"},
    ],
)
def test_bad_parameters_are_refused_the_same_way(app_url, films, mode, params):
    with TestClient(make_app(app_url, mode, MockEmbeddings(dimensions=DIMS))) as api:
        response = api.get("/api/v1/editions", params=params)
    assert response.status_code == 422


@needs_database
@pytest.mark.parametrize("mode", MODES)
@pytest.mark.parametrize("q", ["fast", "brothers escaping", "Kabaka", "zzqx"])
def test_every_answer_has_the_same_shape(app_url, films, mode, q):
    with TestClient(make_app(app_url)) as legacy:
        before = legacy.get("/api/v1/editions", params={"q": "fast"}).json()
    app = make_app(app_url, mode, MockEmbeddings(dimensions=DIMS))
    with TestClient(app) as api:
        response = api.get("/api/v1/editions", params={"q": q, "limit": 2})
    assert response.status_code == 200
    body = response.json()
    EditionPage.model_validate(body)
    assert body.keys() == before.keys()
    card_keys = set(EditionCard.model_fields)
    assert all(set(card) == card_keys for card in body["editions"])
    assert "score" not in json.dumps(body)
    assert len(body["editions"]) <= 2


@needs_database
@pytest.mark.parametrize("mode", MODES)
def test_next_offset_means_the_same(app_url, films, mode):
    app = make_app(app_url, mode, MockEmbeddings(dimensions=DIMS))
    with TestClient(app) as api:
        query = {"q": "brothers family teenager king", "limit": 2}
        first = api.get("/api/v1/editions", params=query).json()
        assert first["next_offset"] == 2
        last = api.get(
            "/api/v1/editions", params={**query, "offset": 2, "limit": 50}
        ).json()
        assert last["next_offset"] is None


@needs_database
def test_off_means_todays_search_exactly(app_url, films, database, caplog):
    caplog.set_level(logging.INFO, logger="veloraug.audit")
    with database.anonymous() as conn:
        expected = [
            s.title for s in viewer.list_editions(conn, limit=25, offset=0, query="ri")
        ]
    with TestClient(make_app(app_url)) as api:
        got = [
            c["title"]
            for c in api.get("/api/v1/editions", params={"q": "ri"}).json()["editions"]
        ]
    assert got == expected and got
    assert events(caplog, "search.completed") == []


# --- Request IDs ----


def test_every_answer_carries_a_request_id():
    with TestClient(create_app(Settings())) as api:
        first = api.get("/api/v1/health").headers["x-request-id"]
        second = api.get("/api/v1/nowhere").headers["x-request-id"]
    assert request_ids.is_safe(first) and request_ids.is_safe(second)
    assert first != second


@pytest.mark.parametrize(
    ("headers", "expected"),
    [
        ({"X-Request-Id": "abc-123.DEF_456"}, "abc-123.DEF_456"),
        ({"CF-Ray": "8f1a2b3c4d5e6f70-JNB"}, "8f1a2b3c4d5e6f70-JNB"),
        (
            {"X-Request-Id": "short", "CF-Ray": "8f1a2b3c4d5e6f70-JNB"},
            "8f1a2b3c4d5e6f70-JNB",
        ),
    ],
)
def test_a_safe_incoming_id_is_kept(headers, expected):
    with TestClient(create_app(Settings())) as api:
        assert (
            api.get("/api/v1/health", headers=headers).headers["x-request-id"]
            == expected
        )


@pytest.mark.parametrize(
    "value", ["short", "x" * 65, 'a"b\\c{d}e', "has space in it", "<script>x</script>"]
)
def test_an_unsafe_incoming_id_is_replaced(value):
    with TestClient(create_app(Settings())) as api:
        got = api.get("/api/v1/health", headers={"X-Request-Id": value}).headers[
            "x-request-id"
        ]
    assert got != value and request_ids.is_safe(got)


def test_the_web_app_may_read_the_id():
    with TestClient(create_app(Settings(allowed_origins=["https://app.test"]))) as api:
        response = api.get("/api/v1/health", headers={"Origin": "https://app.test"})
    assert "x-request-id" in response.headers["access-control-expose-headers"].lower()


def test_outside_a_request_events_have_no_id():
    assert "request_id" not in audit.event("test.event")
    assert "request_id" not in audit.event("test.event", request_id="bad id!")


# --- Search events ----


def test_the_event_lists_match_the_code():
    assert audit.SAFE_OUTCOMES == set(OUTCOMES)
    assert audit.SAFE_SEARCH_MODES == {"legacy", *MODES}


@needs_database
def test_each_search_logs_one_event_without_its_text(app_url, films, caplog):
    caplog.set_level(logging.INFO, logger="veloraug.audit")
    mock = MockEmbeddings(dimensions=DIMS)
    with TestClient(make_app(app_url, "hybrid", mock)) as api:
        answers = [
            api.get("/api/v1/editions", params={"q": q, "offset": offset})
            for q, offset in (
                ("brothers escaping", 0),
                ("Brothers  Escaping", 0),
                ("Kabaka", 0),
                ("films for me@example.com", 0),
                ("brothers escaping", 20),
            )
        ]
    found = events(caplog, "search.completed")
    assert [(e["outcome"], e["offset"]) for e in found] == [
        ("embedded", 0),
        ("cached", 0),
        ("title", 0),
        ("personal", 0),
        ("cached", 20),
    ]
    for event, answer in zip(found, answers, strict=True):
        assert event["search_mode"] == "hybrid"
        assert event["request_id"] == answer.headers["x-request-id"]
        assert event["results"] == len(answer.json()["editions"])
        assert 0 <= event["embed_milliseconds"] <= event["milliseconds"]
    assert found[0]["query_length"] == len("brothers escaping")
    logged = "\n".join(r.getMessage() for r in caplog.records)
    for text in ("brothers", "escaping", "Kabaka", "example.com"):
        assert text.lower() not in logged.lower()


@needs_database
def test_a_fallback_is_an_outcome_not_an_error(app_url, films, caplog):
    caplog.set_level(logging.INFO, logger="veloraug.audit")
    mock = MockEmbeddings(dimensions=DIMS, failures=[EmbeddingError("timeout")])
    with TestClient(make_app(app_url, "hybrid", mock)) as api:
        response = api.get("/api/v1/editions", params={"q": "brothers escaping"})
    assert response.status_code == 200
    (event,) = events(caplog, "search.completed")
    assert event["outcome"] == "failed"


# --- Circuit events ----


def test_the_circuit_logs_when_it_opens_and_closes(caplog):
    caplog.set_level(logging.INFO, logger="veloraug.audit")
    mock = MockEmbeddings(failures=[EmbeddingError("unreachable")] * 6)
    s = Searcher(mock)
    for i in range(8):
        s.lookup(f"query number {i}")
    assert len(events(caplog, "ai_search.circuit_opened")) == 1
    assert s.breaker.state == "open"
    s.breaker._open_until = 0.0  # a minute later
    assert s.lookup("query number 9").outcome == "failed"  # the trial fails
    assert len(events(caplog, "ai_search.circuit_opened")) == 2
    s.breaker._open_until = 0.0
    assert s.lookup("query number 10").outcome == "embedded"
    assert len(events(caplog, "ai_search.circuit_closed")) == 1


def test_a_late_failure_while_open_isnt_news():
    changes = []
    breaker = CircuitBreaker(on_change=changes.append)
    for _ in range(5):
        breaker.failure()
    breaker.failure()  # a request sent before the circuit opened
    assert changes == ["opened"]
    breaker.success()
    breaker.success()
    assert changes == ["opened", "closed"]


# --- What the app is told (Phase 8) ----


@needs_database
@pytest.mark.parametrize(
    ("mode", "describes"),
    [(None, False), ("lexical", False), ("semantic", True), ("hybrid", True)],
)
def test_the_status_says_whether_search_understands_descriptions(
    app_url, mode, describes
):
    with TestClient(make_app(app_url, mode, MockEmbeddings(dimensions=DIMS))) as api:
        status = api.get("/api/v1/status").json()
    assert status["search_describes"] is describes


def test_without_a_provider_descriptions_arent_promised():
    from app.settings_routes import search_describes

    class Request:
        class app:
            class state:
                searcher = Searcher(None, mode="hybrid")

    assert search_describes(Request()) is False
