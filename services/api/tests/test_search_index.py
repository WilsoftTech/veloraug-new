"""The catalogue indexer: Phase 3 of docs/ai-search/.

Every test uses MockEmbeddings: nothing is sent to OpenAI and nothing costs
money. The database tests need a local test Postgres with pgvector: see
tests/db_support.py.
"""

# The owner fixture comes from test_admin; ruff reads each use of it as a
# parameter as redefining the import.
# ruff: noqa: F811

import io
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import editions, search_index
from app.config import Settings
from app.db import Database
from app.embeddings import MAX_INPUT_BYTES, EmbeddingError, MockEmbeddings
from app.main import create_app
from app.search_index import (
    EMBEDDING_VERSION,
    Indexer,
    Stored,
    Title,
    build_document,
    clean,
    content_hash,
    fit,
    plan,
    vector_literal,
)
from tests.db_support import needs_database
from tests.test_admin import owner  # noqa: F401
from tests.test_categories import clean_categories, tag  # noqa: F401
from tests.test_discovery import title
from tests.test_viewer import vj

NOW = datetime(2026, 12, 10, 12, tzinfo=UTC)


def a_title(**changes) -> Title:
    values = dict(
        edition_id=uuid.UUID(int=1),
        kind="movie",
        title="Fast X",
        source_title="Fast X",
        original_title=None,
        year=2023,
        genres=("Action", "Crime"),
        categories=("Hollywood",),
        vj_name="VJ Junior",
        language_name="Luganda",
        overview="Dom Toretto and his family are targeted.",
    )
    values.update(changes)
    return Title(**values)


def stored_for(t: Title, **changes) -> Stored:
    values = dict(
        edition_id=t.edition_id,
        content_hash=content_hash(build_document(t)),
        model="mock-embedding",
        dimensions=64,
        embedding_version=EMBEDDING_VERSION,
        status="indexed",
        attempts=0,
        last_error=None,
        next_attempt_at=None,
        indexed_at=NOW,
    )
    values.update(changes)
    return Stored(**values)


def plan_for(titles, stored=(), **options):
    return plan(
        titles,
        {s.edition_id: s for s in stored},
        model="mock-embedding",
        dimensions=64,
        now=NOW,
        **options,
    )


# --- The document ------------------------------------------------------------


def test_the_document_has_every_detail_in_order():
    assert build_document(a_title()) == (
        "Title: Fast X\n"
        "Type: Movie\n"
        "Year: 2023\n"
        "Genres: Action, Crime\n"
        "Categories: Hollywood\n"
        "Translated into Luganda by VJ Junior\n"
        "Dom Toretto and his family are targeted."
    )


def test_other_titles_appear_only_when_different():
    text = build_document(
        a_title(title="Fast 10", source_title="Fast X", original_title="FAST X")
    )
    assert "Also known as: Fast X" in text
    assert "Original title" not in text
    text = build_document(a_title(original_title="Rápidos X"))
    assert "Original title: Rápidos X" in text
    assert "Also known as" not in text


def test_missing_details_are_left_out():
    text = build_document(
        a_title(
            kind="series",
            year=None,
            genres=(),
            categories=(),
            vj_name=None,
            overview=None,
        )
    )
    assert text == "Title: Fast X\nType: Series\nLanguage: Luganda"


def test_clean_text_gives_the_same_document():
    messy = a_title(
        title="  Fast​ X ",
        overview="Dom  Toretto\nand his\tfamily are targeted.\x00",
    )
    assert build_document(messy) == build_document(a_title())


def test_composed_and_decomposed_accents_are_the_same():
    assert clean("Pokémon") == clean("Pokémon")


def test_a_long_synopsis_is_cut_at_a_word_and_the_rest_kept():
    text = build_document(a_title(overview="word " * 5000))
    assert len(text.encode("utf-8")) <= MAX_INPUT_BYTES
    assert text.startswith("Title: Fast X\n")
    assert "Translated into Luganda by VJ Junior" in text
    assert text.endswith("word…")


def test_fit_counts_bytes_not_letters():
    devanagari = "नमस्ते " * 1000  # 3 bytes a letter
    cut = fit(devanagari, 100)
    assert len(cut.encode("utf-8")) <= 100
    assert cut.endswith("…")
    assert fit("short", 100) == "short"


def test_the_hash_changes_with_the_text():
    assert content_hash("a") != content_hash("b")
    assert len(content_hash("a")) == 32


def test_vector_literal_keeps_32_bit_floats():
    assert vector_literal([0.5, -0.125, 1e-8]) == "[0.5,-0.125,1e-08]"


# --- The plan ------------------------------------------------------------------


def test_a_new_title_is_due():
    found = plan_for([a_title()])
    assert [w.reason for w in found.due] == ["new"]
    assert found.current == 0


def test_an_unchanged_title_is_not_due():
    t = a_title()
    found = plan_for([t], [stored_for(t)])
    assert found.due == [] and found.current == 1


def test_changed_text_is_due():
    t = a_title()
    found = plan_for([a_title(overview="Something else.")], [stored_for(t)])
    assert [w.reason for w in found.due] == ["changed"]


def test_a_new_document_version_is_due():
    t = a_title()
    found = plan_for([t], [stored_for(t, embedding_version=EMBEDDING_VERSION + 1)])
    assert [w.reason for w in found.due] == ["changed"]


def test_another_model_or_length_is_due():
    t = a_title()
    assert [w.reason for w in plan_for([t], [stored_for(t, dimensions=128)]).due] == [
        "model"
    ]
    assert [w.reason for w in plan_for([t], [stored_for(t, model="other")]).due] == [
        "model"
    ]


def test_a_failed_title_waits_until_its_time():
    t = a_title()
    row = stored_for(
        t,
        status="failed",
        last_error="timeout",
        attempts=1,
        indexed_at=None,
        next_attempt_at=NOW + timedelta(minutes=5),
    )
    found = plan_for([t], [row])
    assert found.due == [] and len(found.waiting) == 1
    later = stored_for(
        t,
        status="failed",
        last_error="timeout",
        attempts=1,
        indexed_at=None,
        next_attempt_at=NOW - timedelta(seconds=1),
    )
    assert [w.reason for w in plan_for([t], [later]).due] == ["failed"]


def test_force_makes_everything_due_and_ignores_waits():
    t = a_title()
    waiting = stored_for(t, next_attempt_at=NOW + timedelta(hours=1))
    found = plan_for([t], [waiting], force=True)
    assert [w.reason for w in found.due] == ["forced"]


def test_titles_without_a_vector_come_first():
    old = a_title(edition_id=uuid.UUID(int=1))
    new = a_title(edition_id=uuid.UUID(int=2), title="Kabaka")
    found = plan_for([old, new], [stored_for(old, content_hash=b"x" * 32)])
    assert [w.reason for w in found.due] == ["new", "changed"]


# --- Against a database --------------------------------------------------------


@pytest.fixture
def database(app_url):
    db = Database(app_url)
    db.open()
    yield db
    db.close()


@pytest.fixture
def clean_documents(owner):
    owner.execute("delete from public.search_documents")
    yield
    owner.execute("delete from public.search_documents")


@pytest.fixture
def films(owner, clean_documents, clean_categories):
    """Two published films, one hidden, and a draft."""
    junior = vj(owner, "VJ Junior")
    made = {
        "prison": title(owner, "Prison Break Out", vj_id=junior, genres=("Drama",)),
        "kabaka": title(owner, "Kabaka", vj_id=junior, kind="series"),
        "hidden": title(owner, "Hidden Away", vj_id=junior),
    }
    tag(owner, made["prison"], "Indian")
    owner.execute(
        "update public.editions set status = 'hidden' where id = %s",
        (made["hidden"],),
    )
    made["draft"] = editions.create_draft(
        owner, kind="movie", title="Secret Draft"
    ).edition_id
    return made


def rows(owner):
    return {
        row[0]: row[1:]
        for row in owner.execute(
            """
            select edition_id, status, attempts, last_error, model, dimensions,
                   embedding is not null, content
            from public.search_documents
            """
        ).fetchall()
    }


@needs_database
def test_a_pass_embeds_published_titles_only(owner, database, films):
    mock = MockEmbeddings()
    report = Indexer(database, mock, batch_size=32).run_once()
    assert (report.due, report.embedded, report.failed) == (2, 2, 0)
    assert mock.calls == [("documents", 2)]
    saved = rows(owner)
    assert set(saved) == {films["prison"], films["kabaka"]}
    status, attempts, error, model, dims, has_vector, content = saved[films["prison"]]
    assert (status, attempts, error, model, dims, has_vector) == (
        "indexed",
        0,
        None,
        "mock-embedding",
        64,
        True,
    )
    assert content.startswith("Title: Prison Break Out\n")
    assert "Categories: Indian" in content
    assert "Translated into Luganda by VJ Junior" in content


@needs_database
def test_the_stored_vector_is_the_providers(owner, database, films):
    mock = MockEmbeddings()
    Indexer(database, mock).run_once()
    content, vector = owner.execute(
        "select content, embedding::text from public.search_documents "
        "where edition_id = %s",
        (films["prison"],),
    ).fetchone()
    stored = [float(x) for x in vector.strip("[]").split(",")]
    assert stored == pytest.approx(mock.vector(content), abs=1e-6)


@needs_database
def test_a_second_pass_sends_nothing(owner, database, films):
    mock = MockEmbeddings()
    indexer = Indexer(database, mock)
    indexer.run_once()
    report = indexer.run_once()
    assert (report.due, report.embedded) == (0, 0)
    assert mock.calls == [("documents", 2)]


@needs_database
def test_changed_details_are_embedded_again_and_only_they(owner, database, films):
    mock = MockEmbeddings()
    indexer = Indexer(database, mock)
    indexer.run_once()
    owner.execute(
        "update public.editions set overview = 'Two brothers escape a prison.' "
        "where id = %s",
        (films["prison"],),
    )
    report = indexer.run_once()
    assert report.embedded == 1
    assert mock.calls[-1] == ("documents", 1)
    assert "Two brothers escape a prison." in rows(owner)[films["prison"]][-1]


@needs_database
def test_batches_follow_the_batch_size(owner, database, films):
    mock = MockEmbeddings()
    report = Indexer(database, mock, batch_size=1).run_once()
    assert report.embedded == 2
    assert mock.calls == [("documents", 1), ("documents", 1)]


@needs_database
def test_the_limit_stops_a_pass(owner, database, films):
    mock = MockEmbeddings()
    report = Indexer(database, mock, batch_size=1).run_once(limit=1)
    assert report.embedded == 1
    assert len(mock.calls) == 1


@needs_database
def test_a_failure_marks_the_batch_and_stops_the_pass(owner, database, films):
    mock = MockEmbeddings(failures=[EmbeddingError("timeout", retryable=True)])
    report = Indexer(database, mock, batch_size=1).run_once()
    assert (report.embedded, report.failed, report.error) == (0, 1, "timeout")
    assert len(mock.calls) == 1
    failed = [r for r in rows(owner).values() if r[0] == "failed"]
    assert [(r[1], r[2], r[5]) for r in failed] == [(1, "timeout", False)]
    (wait,) = owner.execute(
        "select next_attempt_at - now() from public.search_documents "
        "where status = 'failed'"
    ).fetchone()
    assert timedelta(minutes=4) < wait <= timedelta(minutes=5)


@needs_database
def test_a_failed_title_waits_then_is_tried_again(owner, database, films):
    mock = MockEmbeddings(failures=[EmbeddingError("unavailable", retryable=True)])
    indexer = Indexer(database, mock, batch_size=32)
    indexer.run_once()
    report = indexer.run_once()
    assert (report.due, report.waiting, report.embedded) == (0, 2, 0)
    owner.execute(
        "update public.search_documents set next_attempt_at = now() - interval '1s'"
    )
    report = indexer.run_once()
    assert report.embedded == 2
    assert {r[:3] for r in rows(owner).values()} == {("indexed", 0, None)}


@needs_database
def test_waits_double_after_each_failure(owner, database, films):
    failures = [EmbeddingError("unavailable", retryable=True)] * 2
    indexer = Indexer(database, MockEmbeddings(failures=failures), batch_size=32)
    indexer.run_once()
    owner.execute(
        "update public.search_documents set next_attempt_at = now() - interval '1s'"
    )
    indexer.run_once()
    (attempts, wait) = owner.execute(
        "select max(attempts), max(next_attempt_at - now()) "
        "from public.search_documents"
    ).fetchone()
    assert attempts == 2
    assert timedelta(minutes=9) < wait <= timedelta(minutes=10)


@needs_database
def test_an_indexed_title_keeps_its_vector_when_re_embedding_fails(
    owner, database, films
):
    mock = MockEmbeddings()
    indexer = Indexer(database, mock)
    indexer.run_once()
    owner.execute(
        "update public.editions set overview = 'New words.' where id = %s",
        (films["prison"],),
    )
    mock.failures.append(EmbeddingError("timeout", retryable=True))
    report = indexer.run_once()
    assert report.error == "timeout"
    status, attempts, error, _, _, has_vector, content = rows(owner)[films["prison"]]
    assert (status, attempts, error, has_vector) == ("indexed", 1, None, True)
    assert "New words." not in content  # The text still matches the vector.


@needs_database
def test_a_claimed_title_is_left_to_its_claimer(owner, database, films):
    owner.execute(
        "insert into public.search_documents "
        "(edition_id, content, content_hash, model, dimensions, next_attempt_at) "
        "values (%s, 'x', %s, 'mock-embedding', 64, now() + interval '5 minutes')",
        (films["prison"], b"x" * 32),
    )
    mock = MockEmbeddings()
    report = Indexer(database, mock).run_once()
    assert (report.due, report.waiting, report.embedded) == (1, 1, 1)
    assert rows(owner)[films["prison"]][0] == "pending"


@needs_database
def test_reindex_embeds_everything_once(owner, database, films):
    mock = MockEmbeddings()
    indexer = Indexer(database, mock, batch_size=1)
    indexer.run_once()
    report = indexer.run_once(force=True)
    assert (report.due, report.embedded) == (2, 2)
    assert len(mock.calls) == 4


@needs_database
def test_a_model_change_re_embeds_with_the_new_length(owner, database, films):
    Indexer(database, MockEmbeddings()).run_once()
    report = Indexer(database, MockEmbeddings(dimensions=128)).run_once()
    assert report.embedded == 2
    assert {r[4] for r in rows(owner).values()} == {128}


@needs_database
def test_unpublishing_hides_the_row_and_republishing_keeps_it(owner, database, films):
    mock = MockEmbeddings()
    indexer = Indexer(database, mock)
    indexer.run_once()
    owner.execute(
        "update public.editions set status = 'hidden' where id = %s",
        (films["prison"],),
    )
    assert indexer.plan().titles == 1
    owner.execute(
        "update public.editions set status = 'published' where id = %s",
        (films["prison"],),
    )
    assert indexer.run_once().embedded == 0  # Unchanged: nothing sent.


@needs_database
def test_status_counts_coverage_and_errors(owner, database, films):
    mock = MockEmbeddings(failures=[EmbeddingError("quota")])
    Indexer(database, mock, batch_size=1).run_once()
    found = search_index.status(database, model="mock-embedding", dimensions=64)
    assert (found.published, found.current, found.waiting) == (2, 0, 1)
    assert found.errors == {"quota": 1}
    assert found.coverage == 0


# --- The command line ------------------------------------------------------------


def run(argv, database, provider=None, settings=None):
    out = io.StringIO()
    code = search_index.main(
        argv,
        settings=settings or Settings(openai_embedding_dimensions=64),
        provider=provider,
        database=database,
        out=out,
    )
    return code, out.getvalue()


@needs_database
def test_dry_run_sends_nothing_and_writes_nothing(owner, database, films):
    code, out = run(["dry-run", "--show", "1"], database)
    assert code == 0
    assert "To embed now:        2" in out
    assert "Estimated cost:      USD 0.0000" in out
    assert "Title: " in out
    assert rows(owner) == {}


@needs_database
def test_paid_commands_ask_for_yes(owner, database, films):
    mock = MockEmbeddings()
    code, out = run(["backfill"], database, mock)
    assert code == 0
    assert "Nothing was sent" in out
    assert mock.calls == [] and rows(owner) == {}
    code, out = run(["backfill", "--yes"], database, mock)
    assert code == 0
    assert "Embedded:            2" in out
    code, out = run(["status"], database, mock)
    assert "Up to date:          2 (100.0%)" in out


@needs_database
def test_retry_failed_clears_waits(owner, database, films):
    failing = MockEmbeddings(failures=[EmbeddingError("timeout", retryable=True)])
    run(["backfill", "--yes"], database, failing)
    code, out = run(["retry-failed", "--yes"], database, MockEmbeddings())
    assert code == 0
    assert "Cleared the wait on 2 titles." in out
    assert {r[0] for r in rows(owner).values()} == {"indexed"}


@needs_database
def test_a_failed_backfill_exits_with_1(owner, database, films):
    failing = MockEmbeddings(failures=[EmbeddingError("refused")])
    code, out = run(["backfill", "--yes"], database, failing)
    assert code == 1
    assert "(refused)" in out


def test_paid_commands_need_a_key():
    code, out = run(["backfill", "--yes"], database=FakeDatabase())
    assert code == 2
    assert "VELORAUG_OPENAI_API_KEY" in out


def test_without_a_database_the_command_line_stops():
    out = io.StringIO()
    assert search_index.main(["status"], settings=Settings(), out=out) == 2
    assert "VELORAUG_DATABASE_URL" in out.getvalue()


class FakeDatabase:
    def close(self):
        pass


# --- In the API ------------------------------------------------------------------


def test_the_indexer_is_off_by_default():
    app = create_app(Settings())
    assert app.state.search_indexer is None


@needs_database
def test_the_api_starts_and_stops_the_indexer(app_url, owner, films):
    settings = Settings(
        semantic_search_indexer_enabled=True,
        openai_api_key="sk-test-not-a-real-key",
        openai_embedding_dimensions=64,
    )
    mock = MockEmbeddings()
    app = create_app(settings, database=Database(app_url), embeddings=mock)
    indexer = app.state.search_indexer
    assert indexer is not None and indexer.provider is mock
    indexer.first_pass_after_seconds = 0
    with TestClient(app):
        for _ in range(200):
            if rows(owner) and all(r[0] == "indexed" for r in rows(owner).values()):
                break
            indexer._stop.wait(0.05)
    assert not indexer._thread.is_alive()
    assert len(rows(owner)) == 2


def test_the_key_never_appears_in_the_indexer():
    settings = Settings(
        semantic_search_indexer_enabled=True, openai_api_key="sk-secret-value"
    )
    app = create_app(settings, database=Database("postgresql://localhost/none"))
    assert "sk-secret-value" not in repr(app.state.search_indexer)


@needs_database
def test_the_app_role_cant_index_a_draft(app_url, films):
    """Even when asked directly: row-level security, not this code, keeps
    unpublished titles from the indexer."""
    with psycopg.connect(app_url) as conn, conn.transaction():
        conn.execute("select set_config('app.user_id', '', true)")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "insert into public.search_documents "
                "(edition_id, content, content_hash, model, dimensions) "
                "values (%s, 'x', %s, 'mock-embedding', 64)",
                (films["draft"], b"x" * 32),
            )
