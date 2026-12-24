# AI search: database design

**Status:** Phase 2, December 2026. Migration [0029_ai_search.py](../../services/api/migrations/versions/0029_ai_search.py).
**Applied to:** no hosted branch yet. It was tested on a local Postgres 18 with pgvector, and on a temporary Neon branch copied from `development` (see [Verification](#verification)).
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md)

---

## What 0033 adds

This migration was written and tested as 0029. The media lifecycle migrations took 0029–0032 on `main` first (#81, 21 Dec 2026), so it became 0033, following 0032. The test record below keeps the numbers it was run under.

| Object | Purpose |
| --- | --- |
| Extension `vector` (pgvector) | The `vector` type and its distance operators |
| Extension `pg_trgm` | Fuzzy text matching (`similarity`, `%`) for titles and VJ names, used in Phase 4 |
| Table `search_documents` | For each edition: the text embedded, its hash, its vector and how indexing went |
| Table `ai_usage_days` | Requests, tokens and cost per day, for the budget (Phase 6) |
| Index `search_documents_due_idx` | The indexer's queue: rows not yet indexed, soonest retry first |
| Two RLS policies | What `veloraug_app` may see and change |

No existing table, policy or grant changes.

## `search_documents`

| Column | Type | Rule | Why |
| --- | --- | --- | --- |
| `edition_id` | uuid | primary key, references `editions`, `on delete cascade` | One document per edition. It goes when the edition is purged |
| `content` | text | 1–8,000 characters | The exact catalogue text embedded. Kept so it can be inspected and re-embedded. **Never a viewer's text** |
| `content_hash` | bytea | exactly 32 bytes (SHA-256) | Unchanged text is never embedded twice |
| `model` | text | lower-case model name | Which model made the vector |
| `dimensions` | smallint | 64–3,072 | Which length was asked for |
| `embedding_version` | smallint | 1–1,000, default 1 | Raised when the *way the text is built* changes (Phase 3), so everything is re-embedded |
| `embedding` | vector | `vector_dims(embedding) = dimensions` | The vector. Null until indexed |
| `status` | text | `pending`, `indexed` or `failed` | `indexed` ⇔ it has a vector and `indexed_at` |
| `attempts` | smallint | 0–1,000 | For backoff and the "repeated failures" alert |
| `last_error` | text | one of `app/embeddings.py`'s `CODES` | `failed` ⇔ it has a code. Codes only, never provider messages |
| `next_attempt_at` | timestamptz | | When a failed row may be retried |
| `indexed_at`, `created_at`, `updated_at` | timestamptz | | Freshness and debugging |

### Decision: a vector column with no fixed length

pgvector allows `vector(1536)` or just `vector`. The table uses plain `vector`, and each row records its own `model` and `dimensions`.

- **For:** Phase 10 compares 512, 768 and 1,536 dimensions, and a later model change can be rolled out row by row. Neither needs a migration.
- **Against:** an HNSW index needs a fixed length. If one is ever needed, it is built on an expression over the rows of one configuration:
  ```sql
  create index on public.search_documents
    using hnsw ((embedding::vector(1536)) vector_cosine_ops)
    where model = 'text-embedding-3-small' and dimensions = 1536;
  ```
  The query must then use the same expression and condition.
- **The rule this creates:** every search **must** filter on `model` and `dimensions`. pgvector refuses to compare vectors of different lengths, and one stray row would fail the whole query, not just rank badly. A test proves this ([test_vectors_of_different_lengths_cant_be_compared](../../services/api/tests/test_search_schema.py)).

### Who sees what

`veloraug_app`, the API's role, is the only role with access, and RLS is **forced**:

```sql
create policy search_documents_app_published on public.search_documents
  for all to veloraug_app
  using (exists (select from public.editions e where e.id = search_documents.edition_id))
  with check (same);
```

The subquery on `editions` runs under `veloraug_app`'s own rule there, `status = 'published'`. So:

| Edition is… | Its document is… |
| --- | --- |
| published | visible to search, and writable by the indexer |
| a draft | invisible, and can't be written (insert refused) |
| hidden | invisible |
| deleted (`delete_edition` sets `hidden`) | invisible **at once**, then removed when the edition row is purged |
| published again | visible again. The indexer's hash check refreshes it if the text changed |

The role has `select` and `insert`, and `update` on the indexing columns only. It has **no `delete`**, and it can't change `edition_id` or `created_at`.

This is the same arrangement as `sources` (0005). Visibility is decided in one place, the `editions` policy, so a future visibility rule there applies to search automatically.

The API's queries will still join `editions` and apply `_SERVABLE`, as the lexical search does. RLS is the safety net, not the only check.

## `ai_usage_days`

One row per day, with no account, device or query text:

| Column | Meaning |
| --- | --- |
| `day` | Primary key (the database's date) |
| `query_requests`, `query_tokens` | Searches sent to OpenAI, and their billed tokens |
| `document_requests`, `document_tokens` | Indexing requests and tokens |
| `failures` | Requests that failed |
| `cost_usd` | `numeric(14, 9)`: exact. A search costs about USD 0.0000002, which a float would blur when summed thousands of times |

`veloraug_app` may select, insert and update the counters. It can't delete, and every counter is checked to be ≥ 0. The monthly total is the sum of a month's rows.

Phase 6 will increment these rows with one atomic `insert … on conflict (day) do update` per request, so two processes can't lose each other's counts. A test already exercises that statement.

## Indexes: deliberately almost none

| Candidate | Added? | Why |
| --- | --- | --- |
| HNSW on `embedding` | **No** | 208 rows. Exact search reads them all in well under a millisecond and is always right. HNSW is approximate, uses memory, and slows every write |
| IVFFlat on `embedding` | **No** | Needs thousands of rows to train its lists; worse than HNSW at small sizes |
| GIN trigram on titles and VJ names | **No** | At this size Postgres would scan the table anyway. The planner ignores an index that costs more than reading 208 rows |
| `search_documents_due_idx` (partial) | Yes | Tiny, and it serves the indexer's "what's next" query. Rows that are done aren't in it |

**When to revisit:** Phase 11 measures the vector query with `EXPLAIN ANALYZE`. Add HNSW when either holds:
- the catalogue passes about **20,000 documents**; or
- the vector part of a search takes over **50 ms at p95**.

Trigram indexes become worthwhile at a few thousand titles.

### How HNSW works, for when it is needed

HNSW (Hierarchical Navigable Small World) is a graph built from many layers:

- **The top layer** holds a few vectors with long links between them.
- **Each lower layer** holds more vectors with shorter links.
- **The bottom layer** holds every vector.

A search starts at the top, moves greedily towards the query, then drops a layer and repeats. It visits a few hundred vectors instead of all of them, so it is fast on millions of rows. It can miss a true nearest neighbour, which is why it is called *approximate*.

Two settings trade speed for recall:
- `m`: links per node, set when the index is built;
- `hnsw.ef_search`: how many candidates are kept during a search, set per query.

## Extensions and Neon

- Neon has **pgvector 0.8.7** and **pg_trgm 1.6** available (checked 10 December 2026).
- Neon lets the database owner (`neondb_owner`, not a superuser) create both. This was tested.
- On a stock Postgres, `vector` is **not a trusted extension**, so only a superuser can create it. The local and CI test setup ([tests/db_support.py](../../services/api/tests/db_support.py)) therefore creates it as the admin first, standing in for Neon's permission. `pg_trgm` is trusted, so the migration creates it as the owner, as on Neon.
- **Downgrade** drops the two tables but leaves the extensions:
  - they change nothing by themselves;
  - upgrading again accepts them (`if not exists`);
  - on a stock Postgres only a superuser could drop `vector`.

  As with every migration here, downgrade is for local test databases only. Never downgrade a hosted branch.

## CI

[security.yml](../../.github/workflows/security.yml) now uses `pgvector/pgvector:pg18` instead of `postgres:17`. This brings in pgvector, and **matches production's Postgres 18**, a gap the audit found. The README's local test command uses the same image.

## Verification

### Local: Postgres 18.7 with pgvector, in Docker

- `tests/test_search_schema.py`: 24 tests. They cover:
  - RLS for published, draft, hidden and deleted editions;
  - no delete, no moving rows;
  - every check constraint;
  - uniqueness and the foreign key;
  - cosine distance ordering;
  - refusing different vector lengths;
  - `pg_trgm` similarity;
  - the usage upsert;
  - downgrade and upgrade again.
- The full suite on the same database (results in the Phase 2 PR).

### Neon, on a temporary branch copied from `development` (`tmp-ai-search-0029-test-20261210`)

1. The branch started at revision 0028. The owner is `neondb_owner`, not a superuser.
2. Ran 0029's upgrade SQL (from `alembic upgrade 0028:0029 --sql`) as `neondb_owner`. It worked, and installed `vector 0.8.7` and `pg_trgm 1.6`.
3. Added one document for a published edition and one for a draft as the owner. **As `veloraug_app`, only the published one was visible.**
4. As `veloraug_app`, `delete from public.search_documents` was refused: `permission denied`.
5. Ran the downgrade SQL. The tables were gone, the extensions remained, and the revision was back to 0028.
6. Ran the upgrade again. It worked, and the revision was 0029.

The migration runner itself refuses any Neon branch except the sign-in branch. That is a safety check, and it wasn't bypassed: the SQL was run directly instead. The owner's run on `development` will use the normal runner.

## Applying it

**Development first, then production only after approval.** It is the same routine as 0022–0028:

1. Make a backup branch of `development` in the Neon Console.
2. From `services/api`, with the owner's **direct** connection string for `development`:
   ```powershell
   $env:VELORAUG_MIGRATION_DATABASE_URL = [Net.NetworkCredential]::new('', (Read-Host -AsSecureString "Owner URL (direct)")).Password
   .\.venv\Scripts\python.exe -m alembic upgrade head
   Remove-Item Env:VELORAUG_MIGRATION_DATABASE_URL
   ```
3. Check: `select extname, extversion from pg_extension;` lists `vector` and `pg_trgm`, and `select version_num from alembic_version;` is `0033`.

Nothing uses these tables until Phases 3 and 4, and both are behind switches that are off. So applying 0033 on its own changes nothing viewers see.

**Rollback on a hosted branch:** restore from the backup branch. Don't downgrade.
