# AI search: the embedding pipeline

**Status:** Part 1 (the provider) is written, as Phase 1, in December 2026. Part 2 (the catalogue indexer) comes with Phase 3.
**Code:** [app/embeddings.py](../../services/api/app/embeddings.py), [tests/test_embeddings.py](../../services/api/tests/test_embeddings.py), [scripts/check_embeddings.py](../../services/api/scripts/check_embeddings.py)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md)

Nothing in this phase is switched on. Phase 1 adds code that nothing calls yet, plus settings that are off by default.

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
$env:VELORAUG_OPENAI_API_KEY = Read-Host -MaskInput "OpenAI key"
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

To be written in Phase 3.
