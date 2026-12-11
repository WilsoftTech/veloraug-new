# AI search: events, request IDs and the unchanged contract

**Status:** Phase 7, written in December 2026. Search events appear only while AI search is on (off by default). Request IDs are on for every request.
**Code:** [app/request_ids.py](../../services/api/app/request_ids.py), [app/audit.py](../../services/api/app/audit.py), [app/viewer_routes.py](../../services/api/app/viewer_routes.py) (`_search`), [app/query_vectors.py](../../services/api/app/query_vectors.py) (`CircuitBreaker.on_change`), [tests/test_search_contract.py](../../services/api/tests/test_search_contract.py)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md), sections 4.1, 8 and 12. Builds on Phases 4 to 6.

---

## Why

Phases 4 to 6 made search smarter, cheaper and capped. This phase makes it **observable** (what happened to each search, and how long it took) and **proves it is safe for old apps** (the answer's shape didn't change).

---

## Request IDs

Every request, not only searches, now gets one ID:

1. The request's own `X-Request-Id` header, if it is a safe token: 8 to 64 letters, digits, `.`, `-` or `_`.
2. Else Cloudflare's `CF-Ray` header, which is on every request through Cloudflare. That ID also appears in Cloudflare's own logs, so one request can be followed from the edge to the API.
3. Else a new random ID.

The ID is:

- returned in the **`X-Request-Id` response header** of every answer, errors included. The web app is allowed to read it (it is in CORS's `expose_headers`). No app shows it yet: a later change could put it in a problem report;
- added as **`request_id` to every audit event** logged while the request is handled: search events, budget events, and also payments, devices and playback.

**Why a header that isn't a safe token is ignored:** anything a client sends ends up in the logs. A strict pattern means no client can break a JSON log line or slip text into it.

**How the ID reaches code deep in a request:** it is kept in a Python **context variable**. Each request has its own value. Starlette copies the context into the worker thread that runs a synchronous route, so `audit.event` finds it without every function having to pass it along. Outside a request (the indexer thread, the command line), there is no ID and the field is left out.

---

## Search events

While AI search is on, **each search** logs one `search.completed` event on the `veloraug.audit` logger, as a JSON line:

```json
{"embed_milliseconds":212,"event":"search.completed","milliseconds":231,
 "occurred_at":"2026-12-11T15:20:01.442+00:00","offset":0,"outcome":"embedded",
 "query_length":17,"request_id":"8f1a2b3c4d5e6f70-JNB","results":12,
 "search_mode":"hybrid"}
```

| Field | Meaning |
| --- | --- |
| `search_mode` | `lexical`, `semantic` or `hybrid` |
| `outcome` | Why the search did or didn't use AI: `embedded`, `cached`, `shared`, `failed`, `budget`, `circuit_open`, `title`, `personal`, `short`, `lexical` ([05-query-guards.md](05-query-guards.md#the-order-a-search-passes-through)) |
| `query_length` | Characters typed. **Never the text** |
| `results` | Titles on this page |
| `offset` | Which page: 0 is the first, more is "load more" |
| `milliseconds` | The whole search, OpenAI and database included |
| `embed_milliseconds` | The part spent getting the query's vector: near 0 unless `embedded`, `shared` or `failed` |
| `request_id` | As above |

**What these answer, once Phase 13 puts them in Loki:**

- How often searches use AI, and how often the cache saves a request: the shares of `embedded` and `cached`.
- How often AI fails: `failed`, `circuit_open` and `budget`.
- How fast search is: `milliseconds` by outcome. The audit's targets are p95 under 500 ms warm and under 1,500 ms uncached.
- How many searches find nothing: `results` = 0 with `offset` = 0.

**What is never logged:** the query, a title, an account or a device. Only fields on `audit.py`'s allowlist are written. `search_mode` and `outcome` must also be one of their known values. A test logs five searches and checks that none of their words appears anywhere in the log output.

**With AI search off,** no search event is logged at all, as before this project.

### Circuit events

The circuit breaker (Phase 5) now reports its changes:

| Event | Level | When |
| --- | --- | --- |
| `ai_search.circuit_opened` | warning | 5 OpenAI failures within a minute, or the trial after a pause failed. Search answers without AI for the next minute |
| `ai_search.circuit_closed` | info | A request worked again |

A failure from a request sent *before* the circuit opened doesn't repeat `circuit_opened`: the circuit was already open.

### All AI search events together

| Event | Phase | Meaning |
| --- | --- | --- |
| `search.completed` | 7 | One per search |
| `ai_search.circuit_opened` / `_closed` | 7 | OpenAI failing / recovered |
| `ai_budget.warning` | 6 | A limit is 80% spent (once a day) |
| `ai_budget.exhausted` | 6 | A limit is spent (once a day) |

---

## The contract, proved unchanged

The Flutter app, including old Android builds that will never update, calls `GET /api/v1/editions?q=…`. AI search may change **which** titles come back and **in what order**. Nothing else. The tests prove this for every mode:

| Test | Proves |
| --- | --- |
| `test_the_published_contract_is_the_same_in_every_mode` | The OpenAPI description of the endpoint, its page and its card is identical with AI search off and in each mode |
| `test_bad_parameters_are_refused_the_same_way` | A `q` too short or too long, a bad `limit`, `offset` or `kind`: still 422 in every mode |
| `test_every_answer_has_the_same_shape` | Every answer validates as `EditionPage`, has the same keys as today's, each card the same fields, and no score leaks out |
| `test_next_offset_means_the_same` | `next_offset` is the next page's offset, or `null` on the last page |
| `test_off_means_todays_search_exactly` | Off: the same titles, in the same order, as `viewer.list_editions`, and no events |

---

## Debugging without an AI assistant

- **A viewer reports a bad search:** ask for the time it happened, and find the `search.completed` events around then. Once an app shows the `X-Request-Id`, search for it directly:
  ```
  docker compose logs api | grep '"request_id":"<id>"'
  ```
  This shows the search's outcome and timing, and any budget or circuit event in that request.
- **Is AI being used at all?**
  ```
  docker compose logs api --since 1h | grep search.completed | grep -o '"outcome":"[a-z_]*"' | sort | uniq -c
  ```
  Mostly `circuit_open`: OpenAI is failing (look for `ai_search.circuit_opened`). Mostly `budget`: run `python -m app.ai_budget report`.
- **Is search slow?** Compare `milliseconds` with `embed_milliseconds`. If most of the time is in the embedding, OpenAI is slow; otherwise it is the database.
- **Tests:** `.\.venv\Scripts\python.exe -m pytest tests\test_search_contract.py -v`.

## Glossary

- **Correlation ID / request ID:** one ID shared by everything a request logs, so the lines can be found together.
- **Context variable:** a Python value that is separate for each request (or task) running at the same time.
- **Contract:** what an API promises its callers: its parameters, errors and answer's shape.
- **p95:** the time 95% of requests finish within.
