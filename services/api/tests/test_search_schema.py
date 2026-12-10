"""Migration 0029, AI search's tables: Phase 2 of docs/ai-search/.

What the API's role can see, add and change in search_documents and
ai_usage_days, the rows' rules, and the migration going down and up again.
The database tests need a local test Postgres with pgvector: see
tests/db_support.py.
"""

# The owner fixture comes from test_admin; ruff reads each use of it as a
# parameter as redefining the import.
# ruff: noqa: F811

import hashlib
import uuid
from contextlib import contextmanager

import psycopg
import pytest

from app import editions
from tests.db_support import delete_editions, migrate, needs_database, owner_query
from tests.test_admin import owner  # noqa: F401
from tests.test_discovery import title
from tests.test_viewer import vj

DIMS = 64


def vector(*values, dims=DIMS):
    values = list(values) + [0.0] * (dims - len(values))
    return "[" + ",".join(str(v) for v in values) + "]"


def document(edition_id, *, text="Title: A film", embedding=None, dims=DIMS):
    return {
        "edition_id": edition_id,
        "content": text,
        "content_hash": hashlib.sha256(text.encode()).digest(),
        "model": "text-embedding-3-small",
        "dimensions": dims,
        "embedding": embedding,
        "status": "indexed" if embedding else "pending",
        "indexed_at_sql": "now()" if embedding else "null",
    }


INSERT = """
    insert into public.search_documents
      (edition_id, content, content_hash, model, dimensions, embedding, status,
       indexed_at)
    values (%(edition_id)s, %(content)s, %(content_hash)s, %(model)s,
            %(dimensions)s, %(embedding)s::vector, %(status)s, {indexed_at})
"""


def insert(conn, row):
    conn.execute(INSERT.format(indexed_at=row["indexed_at_sql"]), row)


@contextmanager
def as_app(app_url):
    """A transaction as the API's role, acting for no user, as
    Database.anonymous() does."""
    with psycopg.connect(app_url) as conn, conn.transaction():
        conn.execute("select set_config('app.user_id', '', true)")
        yield conn


@pytest.fixture
def titles(owner):
    """One published, one draft and one hidden edition."""
    singer = vj(owner, "VJ Schema")
    published = title(owner, "Prison Break Out", vj_id=singer)
    hidden = title(owner, "Hidden Away", vj_id=singer)
    owner.execute(
        "update public.editions set status = 'hidden' where id = %s", (hidden,)
    )
    draft = editions.create_draft(owner, kind="movie", title="Still A Draft").edition_id
    return {"published": published, "hidden": hidden, "draft": draft}


# --- The migration -----------------------------------------------------------


@needs_database
def test_0029_adds_both_tables_with_row_level_security_forced(owner_url, app_url):
    rows = owner_query(
        owner_url,
        """
        select c.relname, c.relrowsecurity, c.relforcerowsecurity
        from pg_class c join pg_namespace n on n.oid = c.relnamespace
        where n.nspname = 'public'
          and c.relname in ('search_documents', 'ai_usage_days')
        order by c.relname
        """,
    )
    assert rows == [("ai_usage_days", True, True), ("search_documents", True, True)]
    extensions = owner_query(
        owner_url,
        "select extname from pg_extension where extname in ('vector', 'pg_trgm') "
        "order by extname",
    )
    assert extensions == [("pg_trgm",), ("vector",)]


@needs_database
def test_0029_goes_down_and_up_again(owner_url, app_url):
    try:
        migrate(owner_url, "0028", down=True)
        assert owner_query(
            owner_url,
            "select count(*) from pg_class where relname in "
            "('search_documents', 'ai_usage_days')",
        ) == [(0,)]
    finally:
        migrate(owner_url)
    assert owner_query(
        owner_url,
        "select count(*) from pg_class where relname in "
        "('search_documents', 'ai_usage_days')",
    ) == [(2,)]


# --- What the API's role sees ------------------------------------------------


@needs_database
def test_the_api_sees_documents_of_published_editions_only(owner, app_url, titles):
    for edition_id in titles.values():
        insert(owner, document(edition_id, embedding=vector(1)))

    with as_app(app_url) as conn:
        seen = conn.execute("select edition_id from public.search_documents").fetchall()

    assert seen == [(titles["published"],)]


@needs_database
def test_a_deleted_edition_disappears_at_once_and_its_row_goes_with_it(
    owner, app_url, titles
):
    published = titles["published"]
    insert(owner, document(published, embedding=vector(1)))

    owner.execute("select public.delete_edition(%s)", (published,))
    with as_app(app_url) as conn:
        assert conn.execute(
            "select count(*) from public.search_documents"
        ).fetchone() == (0,)

    # As purge_deleted_editions does, once its videos' files are gone.
    delete_editions(owner, "id = %s", (published,))
    assert owner.execute(
        "select count(*) from public.search_documents where edition_id = %s",
        (published,),
    ).fetchone() == (0,)


@needs_database
def test_the_api_can_index_a_published_edition(app_url, titles):
    with as_app(app_url) as conn:
        insert(conn, document(titles["published"]))
        conn.execute(
            """
            update public.search_documents
            set embedding = %s::vector, status = 'indexed', indexed_at = now(),
                attempts = attempts + 1, updated_at = now()
            where edition_id = %s
            """,
            (vector(0.6, 0.8), titles["published"]),
        )
        (status,) = conn.execute(
            "select status from public.search_documents where edition_id = %s",
            (titles["published"],),
        ).fetchone()

    assert status == "indexed"


@needs_database
@pytest.mark.parametrize("which", ["draft", "hidden"])
def test_the_api_cant_add_a_document_for_an_edition_it_cant_see(app_url, titles, which):
    with pytest.raises(psycopg.errors.InsufficientPrivilege), as_app(app_url) as conn:
        insert(conn, document(titles[which]))


@needs_database
def test_the_api_cant_delete_documents_or_move_them(owner, app_url, titles):
    insert(owner, document(titles["published"]))

    with pytest.raises(psycopg.errors.InsufficientPrivilege), as_app(app_url) as conn:
        conn.execute("delete from public.search_documents")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), as_app(app_url) as conn:
        conn.execute(
            "update public.search_documents set edition_id = %s", (titles["draft"],)
        )
    with pytest.raises(psycopg.errors.InsufficientPrivilege), as_app(app_url) as conn:
        conn.execute("update public.search_documents set created_at = now()")


# --- The rows' rules ---------------------------------------------------------


@needs_database
@pytest.mark.parametrize(
    ("change", "error"),
    [
        # Indexed needs a vector and a time; a vector needs its own length.
        ("status = 'indexed'", psycopg.errors.CheckViolation),
        (
            f"embedding = '{vector(1, dims=65)}', status = 'indexed', "
            "indexed_at = now()",
            psycopg.errors.CheckViolation,
        ),
        # Failed needs a code, and only app/embeddings.py's codes.
        ("status = 'failed'", psycopg.errors.CheckViolation),
        ("status = 'failed', last_error = 'kaboom'", psycopg.errors.CheckViolation),
        ("content = ''", psycopg.errors.CheckViolation),
        ("content_hash = '\\x00'", psycopg.errors.CheckViolation),
        ("model = 'Not A Model!'", psycopg.errors.CheckViolation),
        ("dimensions = 10", psycopg.errors.CheckViolation),
        ("embedding = '[1,nan]'", psycopg.errors.DataException),
    ],
)
def test_a_row_that_breaks_the_rules_is_refused(owner, titles, change, error):
    insert(owner, document(titles["published"]))

    with pytest.raises(error):
        owner.execute(f"update public.search_documents set {change}")


@needs_database
def test_a_failure_records_its_code(owner, titles):
    insert(owner, document(titles["published"]))

    owner.execute(
        "update public.search_documents set status = 'failed', "
        "last_error = 'rate_limited', attempts = 3, "
        "next_attempt_at = now() + interval '10 minutes'"
    )

    assert owner.execute(
        "select status, last_error, attempts from public.search_documents"
    ).fetchone() == ("failed", "rate_limited", 3)


@needs_database
def test_one_document_per_edition(owner, titles):
    insert(owner, document(titles["published"]))

    with pytest.raises(psycopg.errors.UniqueViolation):
        insert(owner, document(titles["published"], text="Another text"))


@needs_database
def test_an_edition_must_exist(owner):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        insert(owner, document(uuid.uuid4()))


# --- Searching ---------------------------------------------------------------


@needs_database
def test_cosine_distance_ranks_the_closest_first(owner, app_url):
    singer = vj(owner, "VJ Cosine")
    near = title(owner, "Near", vj_id=singer)
    far = title(owner, "Far", vj_id=singer)
    insert(owner, document(near, embedding=vector(0.8, 0.6)))
    insert(owner, document(far, embedding=vector(0.0, 0.0, 1.0)))

    with as_app(app_url) as conn:
        rows = conn.execute(
            """
            select edition_id, round((embedding <=> %s::vector)::numeric, 3)
            from public.search_documents
            where model = 'text-embedding-3-small' and dimensions = %s
              and status = 'indexed'
            order by embedding <=> %s::vector, edition_id
            """,
            (vector(1.0), DIMS, vector(1.0)),
        ).fetchall()

    # 1 - cos: 1 - 0.8 = 0.2 for the near one; 1 - 0 = 1 for the far one.
    assert [(edition_id, float(d)) for edition_id, d in rows] == [
        (near, 0.2),
        (far, 1.0),
    ]


@needs_database
def test_vectors_of_different_lengths_cant_be_compared(owner, titles):
    """Why search filters on model and dimensions: a row from another
    configuration would fail the whole query, not just rank badly."""
    insert(owner, document(titles["published"], embedding=vector(1)))

    with pytest.raises(psycopg.errors.DataException):
        owner.execute(
            "select embedding <=> %s::vector from public.search_documents",
            (vector(1, dims=128),),
        )


@needs_database
def test_fuzzy_matching_is_available(owner):
    (score,) = owner.execute(
        "select similarity('avengers infinity war', 'avengrs infinty war')"
    ).fetchone()

    assert score > 0.4


# --- Usage by day ------------------------------------------------------------


@needs_database
def test_the_api_counts_usage_by_day_but_cant_delete_it(owner, app_url):
    owner.execute("delete from public.ai_usage_days")
    upsert = """
        insert into public.ai_usage_days (day, query_requests, query_tokens, cost_usd)
        values (current_date, 1, %(tokens)s, %(cost)s)
        on conflict (day) do update set
          query_requests = ai_usage_days.query_requests + 1,
          query_tokens = ai_usage_days.query_tokens + excluded.query_tokens,
          cost_usd = ai_usage_days.cost_usd + excluded.cost_usd,
          updated_at = now()
    """
    with as_app(app_url) as conn:
        conn.execute(upsert, {"tokens": 10, "cost": "0.0000002"})
        conn.execute(upsert, {"tokens": 12, "cost": "0.00000024"})
        row = conn.execute(
            "select query_requests, query_tokens, cost_usd::text "
            "from public.ai_usage_days where day = current_date"
        ).fetchone()

    assert row == (2, 22, "0.000000440")
    with pytest.raises(psycopg.errors.InsufficientPrivilege), as_app(app_url) as conn:
        conn.execute("delete from public.ai_usage_days")
    with pytest.raises(psycopg.errors.CheckViolation), as_app(app_url) as conn:
        conn.execute("update public.ai_usage_days set cost_usd = -1")
    owner.execute("delete from public.ai_usage_days")
