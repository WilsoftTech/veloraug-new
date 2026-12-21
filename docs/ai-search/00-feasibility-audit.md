# AI search, Phase 0: feasibility audit

**Date:** 10 December 2026
**Repository state:** `main` at `eab41d3` (version 0.4.1+7), clean
**Scope:** an audit only. No application code, migration or infrastructure was changed. Only read-only `SELECT` statements were run against Neon.
**Decision needed:** the owner's approval of the plan in [section 12](#12-phased-implementation-plan) and answers to the questions in [section 13](#13-decisions-for-the-owner), before Phase 1 begins.

---

## 1. Summary

The proposed stack (OpenAI `text-embedding-3-small`, Python in the existing FastAPI service, pgvector in the existing Neon database) **fits VeloraUG** and needs no new hosted service. pgvector 0.8.7 is available on the production Neon project but not yet installed.

The catalogue is small: **208 published editions** (204 movies and 4 series), 9 VJs and 10 categories. At this size:

- **OpenAI cost is negligible.** Embedding the whole catalogue costs about **USD 0.0006**. One million searches a month would cost about **USD 0.20**, before caching. The USD 5 monthly target is easily met. The budget guard matters as protection against abuse and bugs, not because normal use is expensive.
- **Vector storage is about 1.3 MB** at 1,536 dimensions, against a 38 MB database branch.
- **Exact vector search is enough.** Comparing a query with 208 vectors takes well under a millisecond. **An HNSW index is not justified** until the catalogue reaches tens of thousands of documents.
- **Semantic search runs inside the existing API.** It needs no new worker service, Redis or monitoring product.

The audit found three limits that affect what AI search can achieve. They are set out below so they don't surprise anyone later.

1. **There is no Luganda text in the catalogue.** Every synopsis comes from TMDB in English (187 of 208), or was typed in by an admin (21). Luganda queries can only match English text across languages. OpenAI does not publish Luganda quality figures. Luganda support must be measured with a fluent speaker; it can't be assumed.
2. **Country and original language are not stored.** Queries such as "Indian movies" or "Korean series" depend on loosely-kept categories ("Indian", "Indian Movie", "india") and on whatever the synopsis happens to say. Semantic search will help, but the data gap limits it.
3. **Some problems are not AI problems.** Search today matches on part of a title only. Display titles such as "Don t Breathe" and "InThe Lost Lands" (from file names) and any misspelling get no results. PostgreSQL fuzzy matching (`pg_trgm`, available and free) fixes most of this without OpenAI. The evaluation in Phases 9–10 must tell apart gains from fuzzy matching and gains from embeddings, so the AI is not credited with a lexical fix.

**Recommendation:** go ahead, with the lowest-cost design in [section 4](#4-proposed-architecture). This is one new table, one usage-ledger table, a background indexer thread inside the API, exact cosine search, a hybrid ranking over the existing `/api/v1/editions?q=` endpoint, and everything behind `VELORAUG_SEMANTIC_SEARCH_ENABLED=false` until the release gates pass.

---

## 2. What was examined, and how

| Area | Source | Method |
| --- | --- | --- |
| Search API | [viewer_routes.py](../../services/api/app/viewer_routes.py), [viewer.py](../../services/api/app/viewer.py) | Read |
| Database access and RLS | [db.py](../../services/api/app/db.py), migrations 0005, 0013, 0015, 0016 | Read |
| Configuration | [config.py](../../services/api/app/config.py) | Read |
| Rate limiting | [ratelimit.py](../../services/api/app/ratelimit.py) | Read |
| Background work | `catalogue.Refresher`, [media_worker.py](../../services/api/app/media_worker.py) | Read |
| Containers and server | [compose.prod.yaml](../../infra/compose.prod.yaml), [Dockerfile](../../services/api/Dockerfile), [infra/README.md](../../infra/README.md) | Read |
| Monitoring | [security-alerts.yaml](../../infra/monitoring/security-alerts.yaml), [audit_exporter.py](../../services/api/app/audit_exporter.py) | Read |
| CI | [security.yml](../../.github/workflows/security.yml) | Read |
| Flutter search | [search_screen.dart](../../apps/client/lib/screens/search_screen.dart), `catalogue_api.dart`, `app_en.arb` | Read |
| Neon | Project `veloraug`, branch `main` (production) | Neon API and read-only SQL: extensions, row counts, text lengths, database size, plan |
| OpenAI | developers.openai.com: pricing, embeddings guide, API reference, "your data" | Fetched 10 Dec 2026 |

Historical step reports in `docs/` were not relied on where the code could be read instead.

**Not examined, and why:**

- **The production server's live CPU, memory and disk use.** These need SSH to the Oracle server, which this audit didn't use. They will be measured in Phase 11.
- **Whether Grafana and Loki are running in production.** The repository has Loki alert rules and a CI job that tests them against a throwaway Loki. Nothing in the repository proves a production Loki or Grafana exists. See [section 3.7](#37-monitoring).
- **Neon compute use caused by search.** It can't be told apart from other traffic until Phase 11.

---

## 3. Current architecture

### 3.1 Services

One Oracle Cloud ARM server in Frankfurt (VM.Standard.A1.Flex, 4 cores and 24 GB according to the deployment plan; not re-checked) runs Docker Compose behind a Cloudflare Tunnel. No port is published.

| Container | Role | CPU limit |
| --- | --- | --- |
| `api` | FastAPI, **one uvicorn process** (no `--workers`), role `veloraug_app` | none |
| `media-hooks`, `tusd`, `tusd-storage` | Uploads | none |
| `media-converter` | FFmpeg, no network | 3 cores, 4 GB |
| `media-worker` | Converts and publishes to R2 | 3 cores |
| `media-cleanup` | Publishes and deletes | 0.5 core, 1 GB |
| `audit-exporter` | Optional (`security-audit` profile) | none |
| `cloudflared` | Tunnel | none |

Neon project `veloraug` is on Postgres **18.7**, in `aws-eu-central-1` (Frankfurt, the same city as the server), on Neon's **Launch** plan. Autoscaling is 0.25–8 CU. The production branch `main` is 38 MB logical, and the database is 13 MB.

### 3.2 How search works today

`GET /api/v1/editions?q=…` ([viewer_routes.py:239](../../services/api/app/viewer_routes.py#L239)):

- `q` is 2–80 characters after trimming. It is rate-limited to 300 searches a minute **for everyone together** (the key is `"public"`), in memory.
- The query runs in `Database.anonymous()` as `veloraug_app`, so row-level security applies.
- The match is `lower(title) LIKE '%q%'` over the display title, the source title and the VJ name, with `%`, `_` and `\` escaped ([viewer.py:117](../../services/api/app/viewer.py#L117)).
- Titles that start with the query come first, then alphabetical order, then newest.
- Filters: `kind`, `vj` (slug), `language`, `genre`, `category` (slug), `limit` (≤ 50), and `offset` (≤ 10,000).
- The answer is `EditionPage { editions: EditionCard[], next_offset }`. There are no scores.

**Weaknesses:**

| Weakness | Example |
| --- | --- |
| No typo tolerance | "avengrs" finds nothing |
| Punctuation mismatch | "don't breathe" doesn't match the display title "Don t Breathe" |
| Words must be next to each other, in order | "war infinity" finds nothing |
| Synopsis, genre and category are not searched | "prison escape" finds only a title containing those words |
| No stemming | "fighters" doesn't find "fighter" |
| The only index is `lower(sources.title) text_pattern_ops` | `%q%` can't use it, but at 208 rows a sequential scan costs nothing |

### 3.3 Catalogue and visibility rules

The catalogue is made of these tables: `sources` (the film or series, from TMDB or typed in), `editions` (a VJ's translation of a source), `items` (a movie's one video, or a series' episodes), `vjs`, `categories` and `edition_categories`, and `languages`.

**What `veloraug_app` can see** is enforced by `FORCE ROW LEVEL SECURITY`:

- `editions_app_published`: `status = 'published'`.
- `sources`, `vjs`, `items` and `edition_categories`: only rows reachable from a published edition.
- **Deleting a published edition** (`public.delete_edition`, migration 0015) sets `deleted_at` *and* changes `status` from `published` to `hidden`. So deleted editions are covered by the same rule.
- The code also hides a TMDB source whose copy is older than `SERVE_FOR` (`_SERVABLE` in viewer.py). This is an application rule, not an RLS rule.

**Consequence for AI search:** a search table protected by an RLS policy of the form "its edition is visible" inherits every visibility rule automatically, including future ones. The vector query must still apply `_SERVABLE`, exactly as the lexical query does.

### 3.4 Catalogue size (production, read on 10 Dec 2026)

| Measure | Value |
| --- | --- |
| Published editions | 208 (204 movies, 4 series) |
| Episodes of published series | 146 |
| Drafts / hidden / deleted | 43 / 0 / 0 |
| Sources | 200 |
| VJs | 9 |
| Categories | 10: Action Classics, Chinese, Indian, Indian Movie, Kids, Korean, Nollywood, Sci -Fi, india, sci |
| Editions with at least one category | 23 |
| Published editions with genres | 187 |
| Published editions with typed-in details | 21 |
| Published editions with a synopsis | 208 |
| Synopsis length | average 324 characters, maximum 1,366 |
| Display title differs from source title | 73 (part numbers, stripped punctuation, VJ renames) |
| Original title in another language or script | 79 (Hindi, Telugu, Chinese and others) |
| Languages | 1 (Luganda, `lg`) |
| Published in the last 7 days | 79 |

The catalogue is growing quickly: 38% of it was published in the last week. The plan below assumes it may reach a few thousand editions within the pilot, and stays cheap at 10,000.

### 3.5 Database connections

`psycopg_pool`, `min_size=0`, `max_size=5`, a 15-second wait. Every request runs in one transaction with `app.user_id` set locally, because Neon's pooler runs in transaction mode. A semantic search must **not hold a pooled connection while it waits for OpenAI**. The provider call happens first, outside the transaction, and the database query runs after it.

### 3.6 Background work

- **The media worker** (`media-worker`, `media-cleanup`) works a lease-based queue in `media_originals`, as `veloraug_media`, on CPU-heavy FFmpeg jobs. It is the wrong home for embedding work. Mixing them would give the media role access to the catalogue it doesn't need, and would put the OpenAI key in a container that handles untrusted uploads.
- **The API already runs light background jobs in its own process.** `catalogue.Refresher` refreshes TMDB details through `BackgroundTasks`, and `veloraug_app` is already allowed to update some columns of `sources`. A small, bounded indexer thread in the API follows this existing pattern.

### 3.7 Monitoring

- The codebase reports through **structured JSON log events** (`audit.event(...)`, for example `admin.accounts_searched`) and Docker's `json-file` logs.
- [security-alerts.yaml](../../infra/monitoring/security-alerts.yaml) contains LogQL alert rules for a Loki stream `{app="veloraug"}`. CI tests them against a throwaway `grafana/loki:3.7.11`.
- **Not verified:** whether a production Loki and Grafana exist and receive these logs. The brief assumes they do. If they don't, the plan's alerts are written but not delivered. The owner must confirm (see [section 13](#13-decisions-for-the-owner)).
- There is no Prometheus and no metrics endpoint. The search metrics will therefore be log events with low-cardinality fields, never the query text, following the existing convention.

### 3.8 CI

One workflow, [security.yml](../../.github/workflows/security.yml): ruff, pytest against a `postgres:17` service container, pip-audit, the JavaScript tests and audits, the Flutter audit, and the Loki rule check.

- **`postgres:17` has no pgvector.** CI must switch to `pgvector/pgvector:pg17`, or better `pg18`, to match production. **Production runs Postgres 18 and CI runs 17**: this mismatch exists already.
- There is no Flutter test job in this workflow. The existing `apps/client/test` is run locally. Adding it to CI is optional (Phase 14).

### 3.9 Flutter search

[search_screen.dart](../../apps/client/lib/screens/search_screen.dart) already has:

- a 300 ms debounce and a 2-character minimum;
- suppression of stale answers (a search number, where only the latest is shown);
- loading, empty, error and "load more" states, with deduplication when appending pages.

**Phase 8 is therefore small:** a new placeholder text, a short-query hint, and perhaps a filter row. No new screen and no chatbot.

### 3.10 Dependencies and images

- The API image is Wolfi with exactly pinned `requirements.txt`. The HTTP client in use is `httpx2`.
- The **official `openai` SDK** adds about six packages (`httpx`, `distro`, `jiter`, `sniffio`, `tqdm`, `openai`). These must pass pip-audit and Trivy under the [container audit policy](../../infra/README.md). `jiter` is a compiled package; its ARM64 wheel must be checked on the server, which is gate P2 in the infra README.
- `pgvector` (the Python package) is **not needed**. A vector can be passed as the text `'[0.1,0.2,…]'::vector`. This keeps NumPy out of the API image. NumPy is still used, in the evaluation scripts only, which run in development.

---

## 4. Proposed architecture

```
Flutter search (debounce 300 ms, latest answer only)
        │  GET /api/v1/editions?q=…   (same contract)
        ▼
FastAPI  viewer_routes.list_editions
        │
        ├─ q is short or looks like a title/VJ?  ── lexical only (no OpenAI call)
        │
        ├─ semantic on, budget OK, circuit closed?
        │     ├─ LRU cache (model, dims, normalised q) → hit: vector
        │     └─ miss: reserve budget (DB) → OpenAI embeddings (timeout ≈1.5 s, 0 retries)
        │              └─ failure/timeout/budget → lexical only (fallback)
        │
        ▼  one transaction, Database.anonymous(), RLS applies
   ┌────────────────────────────────────────────────────────────┐
   │ lexical candidates: exact title/VJ, LIKE (today), pg_trgm,  │
   │                     full-text on synopsis/genres/categories │
   │ vector candidates:  ORDER BY embedding <=> $q LIMIT 50      │
   │                     (exact scan, cosine, published only)    │
   └────────────────────────────────────────────────────────────┘
        │
        ▼  Python: exact-match tier first, then RRF(k=60), tie-break published_at, id
   EditionPage { editions, next_offset }   (no scores exposed)

Indexer thread in the API process (every ~5 min, and the CLI on demand):
   read published editions → build document → content hash →
   changed? → batch of ≤32 → reserve budget → OpenAI → upsert search_documents
```

### 4.1 Key choices

| Question | Choice | Why |
| --- | --- | --- |
| Endpoint | **Extend `GET /api/v1/editions?q=`**, with no change to the response | Old Android builds keep working with no app update. The ranking changes on the server only. A versioned endpoint would mean two code paths and a forced app update for no gain. |
| Retrieval modes | `lexical` / `semantic` / `hybrid`, set on the server only (`VELORAUG_SEMANTIC_SEARCH_MODE`) | Clients never choose. That avoids abuse ("semantic for every request") and keeps the contract unchanged. |
| Document granularity | **One document per published edition** (208 today) | Search answers are edition cards. The VJ name, display title and categories belong to the edition. Two VJs translating one film give identical synopsis text, but at USD 0.0006 for everything, deduplicating at source level isn't worth a second join. Identical text is still embedded once per edition; the content hash only stops re-embedding unchanged text. |
| Episodes | **Not embedded separately** | Only 4 series exist, and episode titles are mostly empty. Episode titles can be added to the series document later if the evaluation shows the need. |
| Vector dimensions | **Start at 1,536.** Evaluate 512 and 768 by truncating and renormalising the stored 1,536 vectors (no extra API cost), and check a sample against API-shortened vectors | Storage difference at 208 rows is about 0.8 MB, so the choice is about quality, not money. Smaller is chosen only if nDCG@10 doesn't drop measurably. |
| Vector search | **Exact cosine search (`<=>`), no ANN index** | 208 × 1,536 is about 320,000 multiply-adds, under 1 ms. HNSW gives approximate answers, uses memory and slows writes. Revisit when there are more than about 20,000 documents or the vector query's p95 exceeds 50 ms. |
| Lexical improvement | **Add `pg_trgm`** (titles and VJ names) and **full-text search** with the `simple` configuration on synopsis, genres and categories | Free and local. Fixes typos and punctuation. `simple`, not `english`, because titles and names are not English words and stemming would harm them. Whether `english` helps synopses will be measured. |
| Fusion | **Exact-match tier, then Reciprocal Rank Fusion (k = 60)** | RRF needs no score calibration between cosine distances and trigram scores. The exact tier guarantees that typing "Tehran" or "VJ Ice P" puts those first. |
| Pagination | Rank the full candidate set (at most about 100), then slice by offset | Deterministic and stable across pages. A later page can't repeat or skip a card while the catalogue is unchanged. |
| Indexer | **Bounded background thread in the API**, plus a CLI `python -m app.search_index …` run with `docker compose exec api` | No new service. The OpenAI key lives in one container only. The thread runs as `veloraug_app`, so **it can only ever read and embed published editions**: drafts and personal data are out of its reach by RLS, not by care. |
| Change detection | **Polling with a content hash** (every 5 minutes, 208 rows) | Admin saves never call OpenAI. No triggers and no queue table to maintain. Freshness = minutes after publishing. |
| Budget | **Ledger table in Postgres**, one atomic `UPDATE … WHERE spent + cost <= limit RETURNING` per paid call | Correct across the API process, the CLI and any future second process. It costs one tiny query per cache miss only. |
| Query cache | In-process LRU, 2,000 entries, 24-hour TTL, key = `(model, dims, normalised query)` | The API is one process, so a local cache is enough. If more processes are added, each simply has its own cache: more misses, never wrong answers. |
| Circuit breaker | In-process: open for 60 s after 5 failures in 60 s | Stops a slow or down provider from slowing every search. |
| SDK | Official `openai` SDK, as the brief specifies, behind a small `EmbeddingProvider` protocol | Swappable later. See decision D2 for the lighter alternative. |

### 4.2 The embedded document

Built only from catalogue fields `veloraug_app` can already read:

```
Title: {display_title}            (and "Also known as: {source.title}" if different)
Original title: {original_title}  (if different)
Type: Movie | Series   Year: {year}
Genres: {genres}
Categories: {category names}
Translated into Luganda by {VJ name}
{synopsis: edition overview, else source overview}
```

This is about 140 tokens on average. It contains **no** account, payment, device, admin, upload-key or audit data, and no subtitles or scripts (none are stored).

### 4.3 New database objects (Phase 2)

- `create extension if not exists vector` (owner migration, reversible).
- `public.search_documents`:
  - `edition_id uuid primary key references public.editions(id) on delete cascade`
  - `content text`, `content_hash bytea`, `model text`, `dimensions smallint`, `embedding_version smallint`
  - `embedding vector(1536)` (nullable until indexed)
  - `status` (`pending` / `indexed` / `failed`), `attempts`, `last_error_code`, `next_attempt_at`
  - `indexed_at`, `created_at`, `updated_at`
- RLS forced. The `veloraug_app` policy is `using (exists (select from public.editions e where e.id = search_documents.edition_id))`, which inherits "published only". The role may select, insert, and update specific columns. It may not delete.
- `public.ai_usage_days (day date primary key, tokens bigint, cost_microusd bigint, requests int, failures int)`, holding **no query text**.
- `pg_trgm` GIN indexes on the lower-case display title, the source title and the VJ name. A generated `tsvector` (or expression index) for full-text search.

**Stale rows:** when an edition is hidden or deleted, its row becomes invisible to `veloraug_app` immediately, through RLS. It stays until the edition row is purged, and then goes by `on delete cascade`. If the edition is published again, the hash check refreshes the row. No unpublished content can be returned at any point.

---

## 5. Compatibility assessment

| Existing area | Effect | Risk |
| --- | --- | --- |
| Authentication and authorisation | None. Search stays signed-out, as today | Low |
| Payments, passes, playback, downloads, uploads, conversion, R2 | Not touched | None |
| RLS | One new table, with a policy that **depends on** `editions_app_published`. No existing policy changes | Low; covered by authorisation tests |
| `/api/v1/editions` contract | Same parameters and same response. Only the order and recall of `q` results change | Medium: the ranking changes what viewers see. Mitigated by the feature flag and the exact-title tier |
| Connection pool (5) | One extra short query per search, and an indexer that holds one connection for seconds every 5 minutes | Low |
| FFmpeg contention | Embedding is network I/O. Ranking at most 100 rows is microseconds of CPU. The API has about one core while a film converts | Low; measured in Phase 11 |
| Migrations | Alembic, hand-written SQL, run by the owner with the direct URL, backup branch first, as for 0022–0028 | Standard |
| Container audit policy | About six new Python packages in the API image | Medium: must pass pip-audit and Trivy (decision D2) |
| CI | Postgres service image must have pgvector | Low |
| Admin catalogue workflow | Unchanged. No OpenAI call on save | None |
| Flutter | Text and hints only. Old builds keep working | Low |

---

## 6. Infrastructure requirements

| Need | Provided by | New cost |
| --- | --- | --- |
| pgvector | Neon (0.8.7 available) | none |
| pg_trgm | Neon (1.6 available) | none |
| Embedding API | OpenAI, new account or project with a key restricted to embeddings and a hard spending limit set in the OpenAI dashboard as a second line of defence | usage only |
| Compute | Existing `api` container | none |
| Cache | Process memory, about 2,000 × 6 KB ≈ 12 MB at 1,536 dimensions | none |
| Monitoring | Existing JSON log events, plus Loki rules if Loki exists | none |
| Load testing | Locust, run from a development machine against a **staging** API and a Neon development branch | none |
| Development database | Neon branch `development` (exists, at 0028) plus a backup branch before each migration | none extra within Launch |

---

## 7. Estimated costs

**Verified price** (developers.openai.com/api/docs/pricing, read 10 Dec 2026): `text-embedding-3-small` **USD 0.02 per 1M input tokens**. No Batch API price for embeddings was shown, so the plan doesn't rely on one.

**Verified limits:** at most 8,192 tokens per input, 2,048 inputs per request and 300,000 tokens per request. The `dimensions` parameter is supported, and the default is 1,536.

Everything below is a **projection**. Nothing has been measured yet.

### 7.1 Indexing

| Catalogue | Tokens (≈140 each) | Full index cost | Vector storage at 1,536 / 512 dimensions |
| --- | --- | --- | --- |
| 208 (today) | 29,000 | USD 0.0006 | 1.3 MB / 0.4 MB |
| 2,000 | 280,000 | USD 0.006 | 12 MB / 4 MB |
| 10,000 | 1.4 M | USD 0.03 | 62 MB / 21 MB |

A full re-index after a model change costs the same as the first index.

### 7.2 Queries

The table assumes about 10 tokens per query, **no cache**, and every query sent to OpenAI. In practice, exact-title queries skip OpenAI and repeats hit the cache.

| Monthly searches | Tokens | OpenAI cost |
| --- | --- | --- |
| 1,000 | 10 k | USD 0.0002 |
| 10,000 | 100 k | USD 0.002 |
| 100,000 | 1 M | USD 0.02 |
| 1,000,000 | 10 M | USD 0.20 |
| 10,000,000 | 100 M | USD 2.00 |

### 7.3 Other costs

| Item | Expectation | How it will be confirmed |
| --- | --- | --- |
| Neon storage | Under 2 MB more today, which is negligible on Launch | Phase 2: `pg_total_relation_size` |
| Neon compute | Search already wakes the compute today. Semantic search adds a little CPU per query, not new wake-ups. The indexer's 5-minute poll **could keep the compute awake** when nobody is browsing | Phase 11. If needed, the poll runs only while the API is serving traffic, or every 30 minutes at night |
| Vector index | None (no HNSW) | — |
| Oracle server | No new container, about 12 MB of memory | Phase 11 |
| Other infrastructure | None | — |

**Conclusion:** the expected incremental cost is **well under USD 1 a month** at pilot scale. The proposed limits (USD 0.25 a day and USD 5 a month) are protective ceilings. At USD 0.25 a day, the daily limit allows about 12 million query tokens a day. A burst that big would mean abuse, and the 300-a-minute rate limit is hit first.

---

## 8. Security considerations

1. **The key stays on the server.** `VELORAUG_OPENAI_API_KEY` is a `SecretStr`, in `/opt/veloraug/env/api.env` (mode 600) only. It is never put in Flutter, never logged, and never put into error answers. Use a project-scoped OpenAI key with the smallest permissions available and a dashboard spending limit.
2. **What goes to OpenAI:** public catalogue text (already shown to signed-out viewers) and **viewers' search text**. Search text can contain anything a person types, including names or phone numbers.
   - OpenAI's "your data" page (read 10 Dec 2026) says `/v1/embeddings` data is **not used for training**, is kept for **up to 30 days** for abuse monitoring, and is eligible for Zero Data Retention on request.
   - **The privacy policy (linked through `PRIVACY_POLICY_URL`) must be updated** to say that search text may be sent to OpenAI to improve results, before semantic search is switched on in production.
   - The API should not send obviously personal patterns: an email, or a run of 9 or more digits. Such queries stay lexical.
3. **No raw-query retention.** The existing account-search route already avoids logging search text, and AI search keeps that rule. Logs hold only the length, mode, outcome, latency and cache hit. The cache key is a hash and lives in memory only, for 24 hours.
4. **Authorisation.**
   - Every vector query runs in `Database.anonymous()` under RLS, joins `editions`, and applies `_SERVABLE`.
   - The indexer, running as `veloraug_app`, cannot read drafts.
   - Tests must prove that drafts, hidden, deleted and stale-TMDB editions never appear in lexical, semantic or hybrid results.
5. **Injection.** All SQL stays parameterised. The query vector is passed as a parameter cast to `vector`, never formatted into SQL. `q` keeps its 80-character limit.
6. **Cost abuse.** The existing rate limit applies; semantic search could be given a tighter per-IP limit at Cloudflare. The DB budget ledger is a hard stop, and so is the OpenAI dashboard limit. Retries are bounded: 0 for queries, 2 with jittered backoff for indexing.
7. **Supply chain.** The new packages are pinned exactly and must pass pip-audit and Trivy, as for every image.
8. **Failure isolation.** Any provider error (timeout, 401, 429, 5xx, circuit open, budget spent) means a lexical answer with HTTP 200. Provider messages are never sent to clients.

---

## 9. Implementation risks

| Risk | Likelihood | Effect | Mitigation |
| --- | --- | --- | --- |
| Luganda queries match poorly against English text | **High** | Luganda users see little benefit | Measure with a fluent reviewer (Phase 9). Report Luganda separately. Never claim support the data doesn't show. Possible later fix: admin-written Luganda synopses (a content decision, outside this project) |
| Semantic results look "related but wrong" for short queries | Medium | Worse than today for title searches | Exact tier first. Short or title-like queries bypass embeddings. Similarity threshold. The release gate "no exact-title regression" |
| An evaluation set of 200+ queries for a 208-title catalogue is labour-intensive | High | Phases 9–10 take longest | Start with about 120 queries of mixed types. Grow it to 200 with the owner's help. Judgements need a human. They can't be generated and then claimed as real |
| Indexer keeps Neon compute awake | Medium | Small extra Neon compute bill | Measure. Make the poll interval adaptive |
| The `openai` SDK's dependencies fail the container audit | Low–medium | Blocked image | Alternative: a ~100-line `httpx2` provider (decision D2) |
| Hybrid ranking changes the order viewers know | Medium | Confusion | Feature flag. A limited pilot. Instant rollback by environment variable |
| Category data is inconsistent ("india", "Indian", "Indian Movie") | Already present | Weaker category matching | Report it to the owner. Tidying categories is an admin task, not part of this project |
| Production Loki may not exist | Unknown | Alerts not delivered | Confirm (decision D4). Events are in Docker logs either way |

---

## 10. Environment variables

The brief proposed unprefixed names. This repository's settings all use the `VELORAUG_` prefix through `pydantic-settings` ([config.py:21](../../services/api/app/config.py#L21)), so the variables follow that convention.

| Variable | Proposed default | Notes |
| --- | --- | --- |
| `VELORAUG_SEMANTIC_SEARCH_ENABLED` | `false` | Master switch. Off means today's search exactly |
| `VELORAUG_SEMANTIC_SEARCH_MODE` | `hybrid` | `lexical` / `semantic` / `hybrid` |
| `VELORAUG_SEMANTIC_SEARCH_INDEXER_ENABLED` | `false` | Lets the index be built before search uses it |
| `VELORAUG_OPENAI_API_KEY` | (none) | Secret. Required only when one of the above is on |
| `VELORAUG_OPENAI_EMBEDDING_MODEL` | `text-embedding-3-small` | Stored on each row |
| `VELORAUG_OPENAI_EMBEDDING_DIMENSIONS` | `1536` | Must match the column, or startup refuses |
| `VELORAUG_EMBEDDING_BATCH_SIZE` | `32` | Indexer batch |
| `VELORAUG_EMBEDDING_QUERY_TIMEOUT_SECONDS` | `1.5` | The brief proposed 5 s for everything. A 5 s query wait breaks the 1,500 ms p95 target, so queries and indexing get separate timeouts |
| `VELORAUG_EMBEDDING_INDEX_TIMEOUT_SECONDS` | `10` | Batches |
| `VELORAUG_EMBEDDING_MAX_RETRIES` | `2` | Indexing only. Queries never retry |
| `VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH` | `4` | Shorter queries stay lexical |
| `VELORAUG_SEMANTIC_SEARCH_CACHE_SIZE` | `2000` | 0 turns the cache off |
| `VELORAUG_AI_DAILY_BUDGET_USD` | `0.25` | Hard stop |
| `VELORAUG_AI_MONTHLY_BUDGET_USD` | `5.00` | Hard stop |
| `VELORAUG_OPENAI_PRICE_PER_MTOK_USD` | `0.02` | Used for the ledger. Change it if OpenAI's price changes |

Lexical fallback is always on and can't be switched off, so `SEMANTIC_SEARCH_FALLBACK_ENABLED` is dropped. `SEMANTIC_SEARCH_CACHE_ENABLED` becomes `CACHE_SIZE=0`.

---

## 11. What success will look like

The release gates in the brief stay as proposed. They are confirmed or changed by the owner only after Phase 10 gives a baseline.

| Gate | Target |
| --- | --- |
| Hybrid nDCG@10 versus today's lexical search | ≥ 10% relative improvement |
| Exact-title retrieval | No material regression |
| Unauthorised exposure | 0 |
| Index coverage of published editions | ≥ 99% |
| p95 latency | warm < 500 ms, uncached < 1,500 ms |
| Error rate | < 1% |
| Fallback and budget tests | all pass |
| Cost | < USD 5 a month |

**Two notes the owner should keep in mind:**

- **"Today's lexical search" is the baseline.** It will be compared against both "improved lexical" (trigram and full-text, no AI) and hybrid. If improved lexical alone delivers most of the gain, the report will say so.
- **At about 200 titles, many natural-language queries have only one or two relevant answers.** nDCG and recall can swing a lot with a single judgement. Results will be reported with the number of queries behind each figure.

---

## 12. Phased implementation plan

One branch and one PR per phase. Each PR waits for review, as before.

| Phase | Deliverable | Touches | Needs |
| --- | --- | --- | --- |
| 1 | `app/embeddings.py`: provider protocol, OpenAI provider (timeouts, bounded retries with jitter, 429 handling, token usage), mock provider, cost estimate; settings and validation; unit tests | API code, requirements | Decision D2 |
| 2 | Migration 0033 (written as 0029; renumbered when the media migrations took 0029–0032): `vector`, `pg_trgm`, `search_documents`, `ai_usage_days`, RLS, indexes. Tested up and down on a fresh development branch; CI image with pgvector | migrations, CI | Owner runs it on development |
| 3 | Document builder, indexer thread, CLI (`status`, `dry-run`, `backfill`, `reindex`, `retry-failed`), hash deduplication, failure backoff; tests with the mock provider | API code | A paid OpenAI key **for development** (about 1 cent) |
| 4 | Hybrid search in `viewer.list_editions`: exact tier, trigram, full-text, vector, RRF, the three modes, stable pagination; authorisation tests | API code | — |
| 5 | Cache, circuit breaker, title bypass, personal-pattern filter, in-flight deduplication of identical requests | API code | — |
| 6 | Budget ledger enforcement, budget events, cost report command | API code | — |
| 7 | Endpoint integration, correlation ID in logs, log events, contract tests proving the response is unchanged | API code | — |
| 8 | Flutter: placeholder "Search movies, series, VJs or describe what you want to watch...", hints, widget tests | client | — |
| 9 | `evaluations/semantic_search/`: guidelines, dataset v1 (a tuning set and a held-out set), schema validation in CI | new folder | **Owner and a fluent Luganda reviewer** label queries |
| 10 | Relevance benchmark: today's lexical, improved lexical, vector only, hybrid; at 512, 768 and 1,536 dimensions; broken down by query type | scripts, docs | A development key (a few cents) |
| 11 | Locust tests against a staging API and a development branch; `EXPLAIN ANALYZE`; FFmpeg contention test | docs, scripts | An approved staging environment |
| 12 | Failure and security tests: outage, 401, 429, slow provider, budget exhausted, database down, wrong dimensions, model mismatch, injection | tests | — |
| 13 | Log events and Loki rules for search | `infra/monitoring` | Decision D4 |
| 14 | CI wiring, docs 01–14, final report with a verdict | CI, docs | — |

Phases 5–7 are small and depend on each other. They can be one PR if the owner prefers fewer reviews.

**Nothing in any phase** runs a production migration, deploys, buys a service or switches the flag on without the owner's explicit approval.

---

## 13. Decisions for the owner

| # | Question | Recommendation |
| --- | --- | --- |
| D1 | Approve the architecture in section 4: extended endpoint, indexer in the API, exact search, no HNSW | **Yes** |
| D2 | Use the official `openai` SDK (about 6 new packages in the API image), or a small `httpx2` client the repository already knows how to audit? | **Official SDK** as the brief says, unless it fails pip-audit or Trivy, in which case switch with no other change |
| D3 | Add `pg_trgm` and full-text search as part of "lexical" (a free gain that also benefits viewers when AI is off)? | **Yes** |
| D4 | Is there a production Loki and Grafana receiving `{app="veloraug"}`? | Owner to confirm |
| D5 | Who will review Luganda and mixed-language queries? | Owner to name a fluent reviewer |
| D6 | Create an OpenAI project with a key limited to embeddings and a dashboard spending limit (for example USD 5), for development first | Yes, development key first |
| D7 | Should storing TMDB's original language and country on `sources` be in scope? This would help "Indian" and "Korean" queries | **Not now.** Measure first. It touches the TMDB refresh code |
| D8 | Variable names with the `VELORAUG_` prefix, and separate query and indexing timeouts (section 10) | **Yes** |

---

## 14. Glossary for later phases

- **Embedding:** a list of numbers (1,536 here) that represents the meaning of a text. Texts with similar meaning get vectors that point in similar directions.
- **Cosine distance:** `1 − cos θ` between two vectors. pgvector's `<=>` operator computes it. 0 means the same direction. OpenAI's vectors have length 1, so cosine and dot product give the same ranking.
- **Exact search versus HNSW:** exact search compares the query with every row; it is always correct and fast while the table is small. HNSW is a graph index that finds *nearly* the nearest rows quickly in large tables, at the cost of memory, build time and occasional misses.
- **Reciprocal Rank Fusion:** each list gives a document a score of `1 / (k + rank)`, the scores are added, and the totals are sorted. It uses only positions, so a cosine distance and a trigram score never need to be put on the same scale. k = 60 is the conventional value.
- **nDCG@10:** how close the top 10 results are to the ideal order, weighting graded relevance (0–3) and favouring good results near the top. 1.0 is perfect.

Each later phase's document explains these in depth, with worked examples from VeloraUG's own catalogue.
