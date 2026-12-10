"""AI search: the catalogue's embeddings and what OpenAI has cost.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-10

Phase 2 of docs/ai-search/. See docs/ai-search/02-database-design.md.

search_documents holds, for each edition, the text that was embedded, a hash
of it, the vector and how indexing went. The API's role sees only the rows
of editions it can see, so only published ones: a draft, hidden or deleted
edition's row stays, invisible, until the edition itself is purged, and goes
with it. The role may add and update rows, never delete them.

The vector column has no fixed length. Each row records its model and its
dimensions, and search compares only rows with the model and dimensions it
uses, so a change of either re-indexes row by row instead of needing a
migration, and two lengths are never compared.

ai_usage_days counts requests, tokens and cost by day, for the budget
(Phase 6). It never holds a query's text, an account or a device.

No index is added for the vectors or for fuzzy title matching: at a few
hundred editions, reading every row is quicker than an index. See the
design document for when that changes.
"""

from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

APP_ROLE = "veloraug_app"

# app/embeddings.py's CODES: the only errors a row may record.
ERROR_CODES = (
    "invalid_input",
    "timeout",
    "unreachable",
    "rate_limited",
    "quota",
    "unavailable",
    "refused",
    "bad_request",
    "invalid_response",
    "budget",
)
_CODES = ", ".join(f"'{code}'" for code in ERROR_CODES)

VISIBLE = (
    "exists (select from public.editions e where e.id = search_documents.edition_id)"
)

UPGRADE = [
    # Neon lets the database owner add both. On a stock Postgres, vector
    # needs a superuser: tests/db_support.py adds it first, as Neon would
    # allow. pg_trgm is for fuzzy title matching in Phase 4.
    "create extension if not exists vector with schema public",
    "create extension if not exists pg_trgm with schema public",
    f"""
    create table public.search_documents (
      edition_id uuid primary key
        references public.editions (id) on delete cascade,
      -- The catalogue text that was, or will be, embedded. Never a viewer's.
      content text not null check (char_length(content) between 1 and 8000),
      -- SHA-256 of content: unchanged text isn't embedded again.
      content_hash bytea not null check (octet_length(content_hash) = 32),
      model text not null check (model ~ '^[a-z0-9][a-z0-9.\\-]{{0,63}}$'),
      dimensions smallint not null check (dimensions between 64 and 3072),
      -- Raised when the way content is built changes, to re-embed all.
      embedding_version smallint not null default 1
        check (embedding_version between 1 and 1000),
      embedding public.vector,
      status text not null default 'pending'
        check (status in ('pending', 'indexed', 'failed')),
      attempts smallint not null default 0 check (attempts between 0 and 1000),
      last_error text check (last_error in ({_CODES})),
      next_attempt_at timestamptz,
      indexed_at timestamptz,
      created_at timestamptz not null default now(),
      updated_at timestamptz not null default now(),
      constraint search_documents_indexed_has_vector check (
        (status = 'indexed') = (embedding is not null and indexed_at is not null)
      ),
      constraint search_documents_vector_length check (
        embedding is null or public.vector_dims(embedding) = dimensions
      ),
      constraint search_documents_failure_has_code check (
        (status = 'failed') = (last_error is not null)
      )
    )
    """,
    # The indexer's queue: rows still to embed, soonest first.
    """
    create index search_documents_due_idx
      on public.search_documents (next_attempt_at nulls first)
      where status <> 'indexed'
    """,
    "alter table public.search_documents enable row level security",
    "alter table public.search_documents force row level security",
    "revoke all on table public.search_documents from public",
    f"grant select, insert on table public.search_documents to {APP_ROLE}",
    f"""
    grant update (content, content_hash, model, dimensions, embedding_version,
                  embedding, status, attempts, last_error, next_attempt_at,
                  indexed_at, updated_at)
      on table public.search_documents to {APP_ROLE}
    """,
    # The subquery runs under the role's own rule on editions, which shows
    # published editions only.
    f"""
    create policy search_documents_app_published on public.search_documents
      for all to {APP_ROLE}
      using ({VISIBLE})
      with check ({VISIBLE})
    """,
    """
    create table public.ai_usage_days (
      day date primary key,
      query_requests integer not null default 0 check (query_requests >= 0),
      query_tokens bigint not null default 0 check (query_tokens >= 0),
      document_requests integer not null default 0
        check (document_requests >= 0),
      document_tokens bigint not null default 0 check (document_tokens >= 0),
      failures integer not null default 0 check (failures >= 0),
      -- In USD, exactly: a search costs about 0.0000002.
      cost_usd numeric(14, 9) not null default 0 check (cost_usd >= 0),
      updated_at timestamptz not null default now()
    )
    """,
    "alter table public.ai_usage_days enable row level security",
    "alter table public.ai_usage_days force row level security",
    "revoke all on table public.ai_usage_days from public",
    f"grant select, insert on table public.ai_usage_days to {APP_ROLE}",
    f"""
    grant update (query_requests, query_tokens, document_requests,
                  document_tokens, failures, cost_usd, updated_at)
      on table public.ai_usage_days to {APP_ROLE}
    """,
    # Holds no one's data: the role sees and counts every day.
    f"""
    create policy ai_usage_days_app on public.ai_usage_days
      for all to {APP_ROLE} using (true) with check (true)
    """,
]

# For local test databases only. Never downgrade a hosted branch. The
# extensions stay: they change nothing by themselves, upgrading again
# accepts them, and on a stock Postgres only a superuser could drop vector.
DOWNGRADE = [
    "drop table public.ai_usage_days",
    "drop table public.search_documents",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
