# AI search: the embedding pipeline

**Status:** Part 1 (the provider) is Phase 1, and Part 2 (the catalogue indexer) is Phase 3, both written in December 2026.
**Code:** [app/embeddings.py](../../services/api/app/embeddings.py), [app/search_index.py](../../services/api/app/search_index.py), [tests/test_embeddings.py](../../services/api/tests/test_embeddings.py), [tests/test_search_index.py](../../services/api/tests/test_search_index.py), [scripts/check_embeddings.py](../../services/api/scripts/check_embeddings.py)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md)

Nothing here is switched on. Phase 1 added code that nothing called. Phase 3 adds the indexer, which runs only when `VELORAUG_SEMANTIC_SEARCH_INDEXER_ENABLED` is on, and a command line that sends nothing without `--yes`.

---

## Part 1: the provider

### What it does

It turns text into vectors. The rest of the API sees only one small interface, `EmbeddingProvider`:

```python
class EmbeddingProvider(Protocol):
    model: str
    dimensions: int
    def embed_query(self, text: str) -> Embeddings: ...           # one search, one quick try
    def embed_documents(self, texts: Sequence[str]) -> Embeddings: ...  # many titles, batched, retried
```

There are two implementations:

| Class | Used for | Costs |
| --- | --- | --- |
| `OpenAIEmbeddings` | Real use, through the official `openai` SDK | Tokens, at USD 0.02 per million |
| `MockEmbeddings` | Every automated test | Nothing, and works offline |

**Why a protocol and not a framework:** the interface is two methods. LangChain or similar would add hundreds of packages to an image the [container audit policy](../../infra/README.md) has to keep clean, to wrap one HTTP call. Replacing OpenAI later means writing one class with these two methods. Search, indexing and the database don't change.

### What an embedding is

An embedding model reads a text and returns a fixed-length list of numbers, a **vector**. Here it has 1,536 numbers. The model was trained so that texts with similar meaning get vectors pointing in similar directions:

- "Two brothers break out of jail" and "a daring prison escape" share no words, but their vectors point nearly the same way.
- "Prison escape" and "a wedding comedy" point in different directions.

The angle between two vectors is measured with **cosine similarity**:

```
cos θ = (a · b) / (|a| |b|)      where a · b = a₁b₁ + a₂b₂ + … + a₁₅₃₆b₁₅₃₆
```

OpenAI's vectors already have length 1 (|a| = |b| = 1), so cosine similarity is simply the dot product. A value of 1 means the same direction, and 0 means unrelated. pgvector's `<=>` operator returns the **cosine distance**, 1 − cos θ, so **smaller is closer**. That is what Phase 4 sorts by.

### Dimensions

`text-embedding-3-small` makes 1,536 numbers by default. The API's `dimensions` parameter asks for fewer, and OpenAI says the shorter vector keeps most of the meaning. The model was trained so that the first numbers carry the most information. Fewer dimensions mean less storage and slightly faster comparisons.

At VeloraUG's size the saving is about 0.8 MB, so the choice will be made on search quality alone, in Phase 10. `VELORAUG_OPENAI_EMBEDDING_DIMENSIONS` sets it.

**Changing it later means re-indexing everything.** Vectors of different lengths can't be compared. The settings refuse more than 1,536 for the small model.

### A request, step by step

1. **Check the text** (`check_texts`). Empty or blank text is refused, and so is text over 8,000 **bytes** of UTF-8.
   - OpenAI's limit is 8,192 *tokens*, and a token is never shorter than one byte. A byte limit is therefore always safe, with no tokenizer needed.
   - Bytes matter for scripts like Devanagari: 3,000 letters are 9,000 bytes.
2. **Split into batches** (`batches`). At most `VELORAUG_EMBEDDING_BATCH_SIZE` texts (32) and 290,000 bytes per request. OpenAI's limits are 2,048 inputs and 300,000 tokens.
3. **Ask the meter** (`Meter.allow`). Phase 6's budget will refuse here, *before* anything is sent, when the budget is used up. In Phase 1 nothing refuses.
4. **Send** with the SDK: `model`, `dimensions`, `encoding_format="base64"`, and a timeout of 1.5 s for a search or 10 s for indexing.
   - Base64 sends each number as 4 raw bytes: about 8 KB a vector instead of about 30 KB of JSON digits.
   - `decode_base64` unpacks them with Python's `struct`, as little-endian 32-bit floats. No NumPy is needed in the API image.
5. **Check the answer** (`check_vectors`). The answer is refused as `invalid_response` if any of these fail:
   - one vector for each text;
   - in the right order (rows are sorted by `index` and must be exactly 0…n−1);
   - each the right length;
   - no NaN or infinity;
   - not all zeros;
   - a usage count that isn't negative.
6. **Record** (`Meter.record`) the purpose, the number of inputs, the estimated and billed tokens, the time taken and any error code. **Never the text.**

### Errors

Every provider exception becomes an `EmbeddingError` with one of these codes. The provider's own message is dropped (`raise … from None`), because it can quote the input or describe the account.

| Code | From | Retried? |
| --- | --- | --- |
| `timeout` | No answer in time | Indexing only |
| `unreachable` | Network or DNS failure | Indexing only |
| `rate_limited` | 429 | Indexing only, waiting as long as OpenAI's `Retry-After` asks, up to 20 s |
| `quota` | 429 with `insufficient_quota` (no credit left) | No |
| `unavailable` | 5xx | Indexing only |
| `refused` | 401 or 403: a wrong, revoked or restricted key | No |
| `bad_request` | Other 4xx | No |
| `invalid_response` | An answer that fails step 5 | No |
| `invalid_input` | Text that fails step 1. Nothing is sent | No |
| `budget` | The meter refused | No |

**Searches never retry.** A viewer is waiting, and Phase 4 falls back to plain search at once. Only indexing retries.

### Retries: bounded, with jitter

Indexing tries each batch at most `1 + VELORAUG_EMBEDDING_MAX_RETRIES` times (3 by default). Before retry *n* (counting from 0) it waits:

```
wait = random(0, 1) × min(8 s, 0.5 s × 2ⁿ)
```

So the waits are up to 0.5 s, then up to 1 s, then up to 2 s, and so on, never more than 8 s. This is **exponential backoff with full jitter**:

- **Exponential**, so a struggling provider gets more breathing room each time.
- **Random**, so if many requests failed together they don't all come back at the same moment and fail together again.

The SDK's own retries are switched off (`max_retries=0`). Every attempt goes through this code, so every attempt is counted.

When a batch fails part-way through a long list, the error still carries the tokens and requests spent before the failure (`error.tokens`, `error.requests`). The budget never loses track of money already spent.

### Accounting

`Attempt` is one request's record. `UsageCounter` is a simple in-memory, thread-safe total by purpose:

```
query.requests, query.tokens, query.failures,
documents.requests, documents.tokens, documents.failures
```

`cost_usd(tokens, price)` is `tokens × price ÷ 1,000,000`. **Billed tokens come from OpenAI's own `usage.total_tokens`**, not from the estimate. `estimate_tokens` (UTF-8 bytes ÷ 4, about right for English) is used only before sending: for dry runs and budget checks.

The lasting ledger shared by every process, which *enforces* the daily and monthly limits, is Phase 6. It plugs into the same `Meter` interface, so this code won't change.

### The mock

`MockEmbeddings` hashes each word to four positions of the vector and scales the result to length 1. Texts that share words get similar vectors, and the same text always gets the same vector.

That is enough to test ranking and indexing code without a network. It is **not** a model of meaning: "jail" and "prison" are unrelated to it. Real quality is measured only in Phase 10, with the real model.

`MockEmbeddings(failures=[EmbeddingError("timeout"), …])` raises those errors on the next calls, to test fallbacks.

### Settings

All are off or safe by default. The full table is in the [API README](../../services/api/README.md#settings).

- Turning on `VELORAUG_SEMANTIC_SEARCH_ENABLED` or `VELORAUG_SEMANTIC_SEARCH_INDEXER_ENABLED` without `VELORAUG_OPENAI_API_KEY` stops the API at startup with a clear message.
- The key is a `SecretStr`. It never appears in `repr`, in logs or in error messages, and tests check all three.
- The daily budget can't exceed the monthly one.
- The dimensions can't exceed what the model makes.

### The new packages

`openai 3.66.0` (Apache-2.0), `jiter 0.19.0` and `sniffio 1.3.1`, pinned in [requirements.txt](../../services/api/requirements.txt).

- This SDK version uses the `httpx2` the API already had, so it brings no second HTTP library.
- `jiter` is compiled. Its `manylinux2014_aarch64` wheel for Python 3.13 was confirmed to exist, so the ARM64 server needs no compiler.
- pip-audit runs on these in CI. Trivy runs on the image at the next server build.

### Check a key by hand

With a **development** key, from `services/api`:

```powershell
$env:VELORAUG_OPENAI_API_KEY = [Net.NetworkCredential]::new('', (Read-Host -AsSecureString "OpenAI key")).Password
.\.venv\Scripts\python.exe scripts\check_embeddings.py
Remove-Item Env:VELORAUG_OPENAI_API_KEY
```

It embeds one fixed sentence, about 10 tokens or USD 0.0000002, and prints the model, the dimensions, the vector's length (it should be 1.0000), the billed tokens, the cost and the time. A failure prints only its code: `refused` means a wrong key, and `quota` means the OpenAI project has no credit.

### Debugging without an AI assistant

- **Is the key working?** Run `check_embeddings.py` as above.
- **What does OpenAI return?** In a Python shell in `services/api`:
  ```python
  from app.config import Settings; from app.embeddings import make_provider
  p = make_provider(Settings()); r = p.embed_query("test"); len(r.vectors[0]), r.tokens
  ```
- **How similar are two texts?**
  ```python
  a, b = p.embed_documents(["prison escape", "jail break"]).vectors
  sum(x * y for x, y in zip(a, b))   # cosine similarity, since both have length 1
  ```
- **Failures in the logs:** look for the `veloraug.embeddings` logger, for example `Embedding documents failed: rate_limited (attempt 1 of 3)`. The text is never in the log by design. Reproduce with the same input locally if needed.
- **Tests:** `.\.venv\Scripts\python.exe -m pytest tests\test_embeddings.py -v`. They use a fake HTTP transport inside the real SDK, so they also catch SDK upgrades that change the request or the error types.

---

## Part 2: the catalogue indexer

### What it does

It keeps `search_documents` (migration 0033) in step with the published catalogue:

- **A new title** gets a row and a vector.
- **A title whose details change** gets a new vector.
- **An unchanged title** is never sent to OpenAI again.

Two things run the same code in [app/search_index.py](../../services/api/app/search_index.py):

| Runner | When | Who starts it |
| --- | --- | --- |
| `Indexer`, a thread inside the API | Every 5 minutes, first 60 s after startup | `VELORAUG_SEMANTIC_SEARCH_INDEXER_ENABLED=true` |
| The command line, `python -m app.search_index` | On demand | A person |

Both connect as `veloraug_app` through `Database.anonymous()`. Row-level security shows that role published editions only, so **a draft, a hidden title or anyone's account can't reach OpenAI from here, whatever the code does.** A test proves the role can't even insert a row for a draft.

### The document: what gets embedded

`build_document` turns one edition's catalogue details into a short text:

```
Title: Prison Break Out
Also known as: Prison Break          (only if different)
Original title: …                    (only if different from both)
Type: Movie
Year: 2023
Genres: Drama
Categories: Indian
Translated into Luganda by VJ Junior
Two brothers plan an escape from a state prison…
```

- **Only catalogue fields**, all of them already public on the title's page. No account, payment, device, admin or upload data is read, so none can be in it.
- **The order matters a little.** Labels such as `Genres:` tell the model what each part is. The title and VJ come first, so they are never cut off.
- **Only the synopsis is shortened**, at a word, with "…", to keep the whole text under 8,000 bytes (Part 1's limit).
- **Cleaning makes the text stable** (`clean`): accents in one Unicode form, invisible characters such as zero-width spaces dropped, runs of spaces made one. Without this, re-saving a title with an extra space would change the hash and pay for a new vector that means the same thing.
- **Test films** are indexed under their TMDB title, as the lexical search shows them today, so Phase 4 can compare the two fairly.

The edition's own synopsis is used when an admin wrote one, else the TMDB one: the same `coalesce(e.overview, s.overview)` as the title's page.

### Change detection: a content hash

Each row keeps `content_hash`, the SHA-256 of the exact text its vector was made from. On each pass the indexer rebuilds every title's text (about 200 small strings, in well under a second), hashes it, and compares.

A **hash** is a fixed-length fingerprint of a text. The same text always gives the same 32 bytes, and any change, even one letter, gives completely different ones. Comparing 32 bytes is cheaper and safer than comparing whole texts, and the hash can be stored where the text itself might not be wanted.

**Why polling, not triggers or a queue?** At 200 titles a full comparison costs one small query. Admin saves never call OpenAI and need no new code. A new title is searchable by meaning within about 5 minutes of publishing. A queue table or triggers would be faster but more to maintain and to get wrong.

### Why a title is due

`plan` decides, with no reads or writes of its own, so a dry run and a real run always agree:

| Reason | Meaning |
| --- | --- |
| `new` | No row yet |
| `pending` | A row, never embedded |
| `failed` | The last try failed and its wait is over |
| `changed` | The text changed, or `EMBEDDING_VERSION` was raised |
| `model` | Embedded with another model or length |
| `forced` | A reindex: every title, unchanged or not |

They are embedded in that order: a title with no vector at all comes before one whose vector is merely out of date.

**`EMBEDDING_VERSION`** (in the code, now 1) is raised whenever `build_document`'s wording changes. Every row's stored version then differs, so everything is re-embedded once.

### One pass, step by step

1. **Read** the catalogue and the rows, in one short transaction. Decide what is due.
2. **Add** a `pending` row for each new title in the batch.
3. **Claim** the batch (at most `VELORAUG_EMBEDDING_BATCH_SIZE`, 32): `next_attempt_at = now() + 5 minutes` on rows nobody else holds. Commit.
4. **Embed**, with no transaction open. Part 1's retries happen here.
5. **Save** each row's text, hash and vector together, `status = 'indexed'`. Commit.
6. Repeat until nothing is due, or 400 titles, or a failure.

**Why claims?** The API thread and the command line, or two API processes later, could otherwise embed the same batch at the same moment and pay twice. A claim is just a time in `next_attempt_at`, so if a process dies mid-batch the claim simply expires.

**Why no transaction during step 4?** Neon's pooler runs in transaction mode and the API's pool has 5 connections. Holding one for up to a minute while OpenAI answers would starve viewers' requests.

**A title unpublished between steps 3 and 5** becomes invisible to the role, so step 5 updates nothing for it. No vector for an unpublished title is ever written.

### Failures and backoff

The pass **stops at the first failure**: if OpenAI is down or the account has no credit, asking 200 more times helps nobody.

The failed batch's rows record it:

```
attempts        + 1
next_attempt_at  now() + min(6 hours, 5 minutes × 2^(attempts before))
```

So a title waits 5 minutes, then 10, 20, 40… up to 6 hours. This is the same exponential backoff as Part 1, on a longer scale: Part 1's retries cover a blip of seconds, these cover an outage of hours.

- **A title with no vector yet** becomes `failed`, with the error's code (`timeout`, `quota`, …). Never a provider message.
- **A title that already has a vector**, whose text changed, **keeps its old vector and stays `indexed`**. A slightly old description serves search better than none. Its `attempts` and `next_attempt_at` still record the failure, and its stored text stays the old one, so the text always describes the vector beside it.

`retry-failed` clears the waits, for when the cause is fixed (credit added, key replaced).

### The thread

- Started in the API's lifespan, only when the switch is on and a database is configured. Turning the switch on without `VELORAUG_OPENAI_API_KEY` stops the API at startup (Phase 1).
- First pass 60 s after startup, then every `VELORAUG_SEMANTIC_SEARCH_INDEX_INTERVAL_SECONDS` (300). The delay means a crash loop can't spend money quickly.
- It catches every error, logs only the error's type, and tries again next pass. A bug in the indexer can't stop the API.
- On shutdown it finishes the batch in hand, waiting at most 15 s. A batch still waiting on OpenAI is left to its claim.
- Logs one line per pass that did something: `Search index: embedded 12, failed 0, 1680 tokens, USD 0.000034`. Never a title or its text.

**Neon compute:** each pass is one small query. A poll every 5 minutes could keep a scaled-to-zero compute awake when nobody is browsing. Phase 11 measures this; if it matters, the interval can be raised to 30 minutes or more with the setting.

### The command line

From the API's container on the server, or `services/api` locally with `VELORAUG_DATABASE_URL` set:

```
docker compose exec api python -m app.search_index status
docker compose exec api python -m app.search_index dry-run --show 2
docker compose exec api python -m app.search_index backfill            # shows the cost, sends nothing
docker compose exec api python -m app.search_index backfill --yes      # sends and pays
docker compose exec api python -m app.search_index reindex --yes
docker compose exec api python -m app.search_index retry-failed --yes
```

| Command | Costs | Does |
| --- | --- | --- |
| `status` | Free | Published titles, how many are up to date (coverage), what is due and why, failures by code, last embedded |
| `dry-run [--show N] [--all]` | Free | What `backfill` (or with `--all`, `reindex`) would send, estimated tokens and cost; `--show` prints the texts. Writes nothing |
| `backfill --yes [--limit N]` | Paid | Embeds everything due now |
| `reindex --yes` | Paid | Embeds every title again. Ignores waits and other processes' claims |
| `retry-failed --yes` | Paid | Clears failed titles' waits, then backfills |

**Paid commands without `--yes` print the plan and the estimated cost, then stop.** Exit codes: 0 worked, 1 embedding failed, 2 couldn't start (no database URL, no key, database unreachable).

### What a backfill costs

About 200 titles × about 140 tokens = **about 28,000 tokens = USD 0.0006**. A reindex costs the same. Day to day, only new or edited titles are sent: a few cents a year.

### Applying it on development

This needs 0033 on `development` first (see [02-database-design.md](02-database-design.md#applying-it)) and a **development** OpenAI key (decision D6). With both:

1. `status` and `dry-run --show 2`: check the texts look right. Free.
2. `backfill`: read the estimate. Then `backfill --yes`: about USD 0.0006.
3. `status` again: coverage should be 100%.

None of this has been run against OpenAI yet. Phase 3 was tested only with the mock provider.

### Debugging without an AI assistant

- **Is the catalogue indexed?** `status`. Coverage under 100% with nothing waiting means the indexer isn't running: check the switch and the logs.
- **What text does a title get?** `dry-run --all --show 300`, then search the output. Or in SQL, as the owner: `select content from public.search_documents where edition_id = '…';`
- **Why is a title failing?**
  ```sql
  select edition_id, status, attempts, last_error, next_attempt_at
  from public.search_documents where attempts > 0 order by attempts desc;
  ```
  `refused`: the key. `quota`: no credit. `timeout` / `unavailable`: OpenAI's side; it will retry.
- **Logs:** the `veloraug.search_index` logger for passes, `veloraug.embeddings` for each request.
- **Force one title again:** as the owner, `update public.search_documents set content_hash = sha256('force'::bytea) where edition_id = '…';` makes it look changed. Or run `reindex`.
- **Tests:** `.\.venv\Scripts\python.exe -m pytest tests\test_search_index.py -v`. All use `MockEmbeddings`, so they are free and offline; the database ones need the local pgvector Postgres from the README.
