# AI search: guards in front of the query's embedding

**Status:** Phase 5, written in December 2026. Off by default, like all of AI search.
**Code:** [app/query_vectors.py](../../services/api/app/query_vectors.py), [app/search.py](../../services/api/app/search.py) (`Searcher.lookup`), [tests/test_query_guards.py](../../services/api/tests/test_query_guards.py)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md), sections 4 and 8. Builds on [04-hybrid-search.md](04-hybrid-search.md).

---

## Why

In Phase 4, every search of 4 characters or more was sent to OpenAI. Each one cost a tiny amount, made the viewer wait up to 1.5 s, and sent the viewer's text out of VeloraUG. Phase 5 sends a search only when it is worth it and safe, and stops waiting on OpenAI when it is down.

**Results don't get worse.** Every guard that skips OpenAI gives either a stored vector (the same answer) or no vector (the answer lexical search gives, as when OpenAI fails).

---

## The order a search passes through

`Searcher.lookup` runs these checks in order, and stops at the first one that decides. Each check has an **outcome**, which is counted (`Searcher.outcomes`) and which Phase 7 will log.

| # | Check | Outcome | Asks OpenAI? | Vector? |
| --- | --- | --- | --- | --- |
| 1 | Lexical mode, or no provider | `lexical` | No | None |
| 2 | Looks like an email or a phone/ID number | `personal` | **Never** | None |
| 3 | Shorter than `VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH` (4) | `short` | No | None |
| 4 | Is exactly a published title or VJ name | `title` | No | None |
| 5 | The same query was embedded in the last 24 h | `cached` | No | Stored |
| 6 | OpenAI failed 5 times in the last minute | `circuit_open` | No | None |
| 7 | The same query is being embedded right now | `shared` (or `failed`) | No | The other search's |
| 8 | Otherwise | `embedded` (or `failed`) | **Yes** | New |

Only `embedded` and the failed requests cost anything. The personal check comes before the cache on purpose: a personal query is never even hashed into the cache.

---

## 1. Personal details are never sent

The audit (section 8) promised that obviously personal text stays in VeloraUG. `looks_personal` catches:

- **Email addresses:** something, `@`, something, `.`, something.
- **Long numbers:** 9 digits or more, allowing the spaces, dashes, dots, slashes and brackets people type: `0772123456`, `0772 123 456`, `+256 (772) 123-456`, and a national ID number like `CM90012345678ABC`.

Not caught, on purpose: years (`1917`, `2012`), `top 10`, `ocean's 11`. A title with 9 digits in a row would be searched without AI, which is harmless.

**This is a safety net, not a privacy guarantee.** A name typed as a search ("films Jane Namubiru likes") still goes to OpenAI in `semantic` and `hybrid` modes. The privacy policy must say so before those modes are switched on in production (audit, section 8).

## 2. The title bypass

If the query is exactly a published title (shown, TMDB or original) or a VJ's name (with or without "VJ"), the exact tier (Phase 4) already puts it first. Embedding it would cost money and time for nothing.

- `NameBook` keeps every name, normalised as the exact tier compares them, and **reads them again every 5 minutes** (`NAMES_TTL_SECONDS`). It reads as the API's role, so published titles only.
- **What a stale list can do:** for up to 5 minutes, a newly published title's exact search is embedded (a tiny cost), or a just-removed title's name isn't (that search gets no "meaning" results). It can **never** show a hidden title: what is shown is decided by the database query, under row-level security, not by this list.
- If the database can't be read, nothing is bypassed, and it is asked again only after 5 minutes, not on every search.

**The trade-off:** a bypassed search ranks the rest of its results lexically. Typing `Kabaka` gets Kabaka first and then titles with similar words, but not titles that are only similar in meaning. This is the audit's design ("short or looks like a title → lexical only"). Phase 10 can measure whether it matters.

## 3. The cache

Many viewers type the same things. A query's vector never changes for a given model, so it is stored.

- **Key:** SHA-256 of `model`, `dimensions` and the normalised query. Changing the model or length never reuses an old vector. **The cache holds no query text**, only 32-byte hashes and vectors.
- **Normalised:** compatibility characters unified (`ＦＡＳＴ` → `fast`), case folded, spaces collapsed. `Prison  BREAK` and `prison break` are one entry. The normalised form is also what is embedded, so the stored vector belongs to exactly its key.
- **Least recently used**, up to `VELORAUG_SEMANTIC_SEARCH_CACHE_SIZE` entries (2,000), each kept 24 hours. `0` turns the cache off.
- **Packed:** each vector is kept as 32-bit floats, 4 bytes a number: about **6 KB** at 1,536 dimensions, so **about 12 MB** for 2,000 entries. A plain Python list would take about 48 KB a vector, nearly 100 MB in all. Vectors are rounded to 32 bits when first embedded too (`as_float32`), which is what OpenAI sends and pgvector stores, so a cached vector equals the one first used.
- **Failures aren't cached:** the next identical search tries again.
- **One process, one cache.** The API is one process today. More processes would each have their own: more misses, never wrong answers.

## 4. The circuit breaker

Without one, an OpenAI outage makes **every** search wait the full 1.5 s timeout before falling back. A circuit breaker notices the outage and stops trying for a while.

It works like the electrical kind, in three states:

```
 closed ──5 failures within 60 s──▶ open ──60 s later──▶ half open
   ▲                                  ▲                      │
   └──────── trial works ─────────────┼──── trial fails ─────┘
```

- **Closed:** searches go to OpenAI. Failures are counted; a success clears the count.
- **Open:** nobody asks OpenAI for 60 s. Searches answer lexically at once.
- **Half open:** **one** search is let through as a trial. If it works the circuit closes; if it fails it opens for another 60 s. Other searches during the trial don't wait for it.

So during an outage, viewers wait on OpenAI about once a minute, not on every search.

**What counts as a failure:** the provider's faults (`timeout`, `unreachable`, `rate_limited`, `unavailable`, `refused`, `quota`, `bad_request`, `invalid_response`) and any unexpected exception. Not `invalid_input` (the text, not the provider) or `budget` (our own limit, Phase 6): those say nothing about OpenAI's health.

## 5. Identical searches at the same moment

The Flutter app waits 300 ms after typing stops, but many viewers can still type the same popular query at once, before the first answer is cached. Without this guard each would pay and wait separately.

`InFlight` keeps one entry per query being embedded:

- The **first** search (the leader) asks OpenAI.
- **Later identical searches** wait for the leader's answer instead (`shared`), for at most the query timeout plus 0.5 s.
- If the leader fails, they all fall back to lexical (`failed`) **without sending their own requests**: an identical request seconds later would most likely fail the same way.
- The entry is always removed when the leader finishes, even after an unexpected error, so nothing waits on a dead entry.

---

## Settings

No new settings. These now take effect:

| Variable | Default | Effect |
| --- | --- | --- |
| `VELORAUG_SEMANTIC_SEARCH_CACHE_SIZE` | `2000` | Cache entries. `0` turns the cache off |
| `VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH` | `4` | Now counted on the normalised query |
| `VELORAUG_EMBEDDING_QUERY_TIMEOUT_SECONDS` | `1.5` | Also sets how long a shared search waits (plus 0.5 s) |

The breaker's numbers (5 failures, 60 s window, 60 s open) and the cache's 24 hours are constants in `app/query_vectors.py`, as the audit proposed. They can become settings if Phase 11's load tests show a need.

---

## Thread safety

FastAPI runs these routes in a thread pool, so several searches run at once. The cache, the breaker, the in-flight table, the name list and the outcome counter each have a lock. Nothing holds a lock while OpenAI or the database is asked. The tests run four overlapping searches and check that exactly one request is sent.

---

## What's still to come

| Missing | Phase |
| --- | --- |
| A hard budget: stop paying when the daily or monthly limit is reached | 6 (done: [06-budget.md](06-budget.md)) |
| Logging each outcome as an event, with a correlation ID | 7 |
| Whether the title bypass costs relevance, and a tuned similarity floor | 10 |
| Behaviour under load | 11 |

**Before `semantic` or `hybrid` mode is switched on in production:** Phase 6's budget, and the privacy-policy update. Everything here was tested with the mock provider only.

---

## Debugging without an AI assistant

- **What is search doing?** `app.state.searcher.outcomes` counts each outcome since the process started. Mostly `circuit_open` means OpenAI is failing: look for `veloraug.search` warnings `Search fell back to lexical: <code>`.
- **Is the breaker open?** `app.state.searcher.breaker.state`: `closed`, `open` or `half_open`. It recovers by itself; restarting the API also closes it.
- **A query should have been sent but wasn't:** check it against the table above, in order. `looks_personal('…')` and `normalise_query('…')` can be called from a Python shell in `services/api`.
- **Clear the cache:** restart the API. Nothing else is needed, because the cache is only memory.
- **Tests:** `.\.venv\Scripts\python.exe -m pytest tests\test_query_guards.py -v`. Most need no database and run in about a second.

## Glossary

- **Cache:** stored answers, reused instead of asking again.
- **LRU (least recently used):** when the cache is full, the entry unused for longest is dropped.
- **TTL (time to live):** how long an entry is kept at most.
- **Circuit breaker:** stops calling a failing service for a while, then tests it with one call.
- **Half open:** the breaker's trial state: one request allowed.
- **In-flight deduplication:** identical requests made at the same moment share one call.
