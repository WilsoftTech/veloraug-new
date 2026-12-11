# AI search: the budget

**Status:** Phase 6, written in December 2026. Off by default, like all of AI search.
**Code:** [app/ai_budget.py](../../services/api/app/ai_budget.py), [tests/test_ai_budget.py](../../services/api/tests/test_ai_budget.py)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md), sections 4.1 ("Budget"), 7 and 8. Uses the `ai_usage_days` table from [02-database-design.md](02-database-design.md).

---

## What it does

AI search can't spend more than two limits:

| Variable | Default | Limit |
| --- | --- | --- |
| `VELORAUG_AI_DAILY_BUDGET_USD` | `0.25` | Each UTC day |
| `VELORAUG_AI_MONTHLY_BUDGET_USD` | `5.00` | Each calendar month (UTC) |
| `VELORAUG_OPENAI_PRICE_PER_MTOK_USD` | `0.02` | The price the ledger counts with: change it if OpenAI's changes |

**Before** each request to OpenAI, whether a viewer's search, the indexer, or the command line, its estimated cost is **reserved** in the database. The request is sent only if both limits still hold afterwards. **After** the request, the reservation is corrected to what OpenAI actually billed.

Once a limit is reached:

- **Search** answers without AI (outcome `budget`), exactly as when OpenAI is down. Viewers still get results.
- **The indexer** stops its pass. The titles it was about to embed wait (code `budget`) and are tried again later, with the usual backoff.
- Nothing else in VeloraUG is affected.

At pilot scale the expected spend is under USD 1 a month (audit, section 7), so these limits are **ceilings against accidents and abuse**, not something normal use reaches. A second limit should also be set in OpenAI's dashboard (decision D6): if this code had a bug, OpenAI would still stop.

---

## Why in Postgres, not memory

The API, the indexer thread inside it, and the indexer's command line (run with `docker compose exec`) are separate users of one budget. A counter in each process's memory would let each spend the full limit. Postgres is the one place all of them share, and its row locks make the check-and-spend **atomic**.

## Reserve, then correct

### 1. Reserve (`BudgetLedger.allow`)

```
estimated cost = estimated tokens × price ÷ 1,000,000, rounded up to the nano-dollar
```

The estimate is about 4 bytes of text a token (Phase 1's `estimate_tokens`). In one short transaction:

```sql
insert into ai_usage_days (day) values (today) on conflict do nothing;

update ai_usage_days u
set cost_usd = u.cost_usd + :cost
where u.day = :today
  and u.cost_usd + :cost <= :daily_limit
  and u.cost_usd + :cost + (this month's earlier days) <= :monthly_limit
returning ...;
```

- **One row updated:** the money is reserved, and the request is sent.
- **No row:** a limit would be passed. `EmbeddingError("budget")` is raised **before anything is sent**. A test checks that the third of three requests never reaches the provider.

**Why this is safe with many processes at once.** The `UPDATE` locks today's row. Under Postgres's default isolation (READ COMMITTED), a second process waiting on that lock **re-checks its `WHERE` against the first one's new total** when the lock is released. Two reservations can't both slip under a limit only one of them fits. A test runs 20 threads, each with its own connection, racing for room for exactly 7 requests: exactly 7 succeed, every time.

The monthly check adds this month's **earlier** days to today's locked row, rather than summing the whole month in one subquery. Today's row is the only one that changes during the day, and its value is the locked, re-checked one.

### 2. Correct (`BudgetLedger.record`)

After the request, the provider reports the tokens OpenAI billed (its own count), or 0 if it failed. The day's row gets:

```
cost_usd           + (billed cost − reserved cost)      never below 0
query_ or document_requests + 1
query_ or document_tokens   + billed tokens
failures           + 1 if it failed
```

So a **failed request is refunded** (OpenAI doesn't bill it) and counted as a failure, and the ledger ends up holding OpenAI's own numbers. Retries are separate requests: each is reserved and recorded.

### Money as exact decimals

Costs are `Decimal` in Python and `numeric(14, 9)` in Postgres, never floating point: a search costs about USD 0.0000002, and adding millions of those as floats would drift. Each cost is **rounded up** to the nano-dollar, so even a one-token request counts.

---

## When the ledger can't be read

If the database can't be reached when reserving, **nothing is sent**. An unknown budget is treated as a spent one. (Search would fail anyway in that case, since it needs the same database.)

If recording fails after a request, the answer is still used and a warning is logged. The reservation stays in place, so the ledger shows a little more spent than was billed, never less.

Without a database configured at all, the API makes no embedding provider, so AI search can't send anything.

---

## Days and months are UTC

OpenAI's usage pages count in UTC, so the ledger does too. In Kampala (UTC+3) a new budget day starts at 03:00.

---

## Events

Two structured events go to the `veloraug.audit` logger, as JSON lines like every other VeloraUG event, **once a day per limit per process**:

| Event | When | Fields |
| --- | --- | --- |
| `ai_budget.warning` | A reservation takes a limit to 80% or more | `reason`: `daily_budget` or `monthly_budget`; `percent` |
| `ai_budget.exhausted` | A request is refused | the same |

Example:

```json
{"event":"ai_budget.exhausted","occurred_at":"2026-12-11T14:02:11+00:00","percent":100,"reason":"daily_budget"}
```

They hold no query, title, account or token. Phase 13 can alert on them in Loki, if a production Loki exists (decision D4). Until then they are in the API container's logs: `docker compose logs api | grep ai_budget`.

---

## The report

Free to run: it only reads the ledger.

```
docker compose exec api python -m app.ai_budget report
docker compose exec api python -m app.ai_budget report --days 7
```

```
Day (UTC)    Searches    Tokens  Indexing    Tokens  Failed          USD
2026-12-11         40       400         1      4000       2     0.000088
Today:       USD 0.000088 of 0.25 (0.0%), USD 0.249912 left
This month:  USD 1.000088 of 5.00 (20.0%), USD 3.999912 left
```

"Searches" and "Indexing" are requests to OpenAI, not searches by viewers: cached, bypassed and personal searches (Phase 5) cost nothing and aren't counted here.

---

## What a request now costs in time

Each search that goes to OpenAI adds two tiny database statements: the reservation before and the correction after. They take a few milliseconds each. Searches answered from the cache, the title bypass, or any other Phase 5 guard touch neither. Phase 11 measures this under load.

---

## A small Phase 5 change

The circuit breaker used to treat a budget refusal as a **success**. In the breaker's half-open trial, that would have closed the circuit without OpenAI being asked at all. Now a refusal **releases** the trial instead (`CircuitBreaker.release`): the circuit stays half open, and the next search that is allowed by the budget tests OpenAI for real.

---

## Debugging without an AI assistant

- **What has been spent?** `python -m app.ai_budget report`. Or as the owner, in SQL:
  ```sql
  select * from public.ai_usage_days order by day desc limit 7;
  ```
- **Search has stopped using AI:** look for `ai_budget.exhausted` in the logs. The report shows which limit. It resumes by itself the next UTC day, or the next month for the monthly limit. To resume sooner, raise the limit in `/opt/veloraug/env/api.env` and restart the API.
- **The numbers differ from OpenAI's dashboard:** a small difference is normal. OpenAI rounds and groups by its own clock. A large difference means the price setting is out of date, or a request was sent without this ledger (the command line's paid commands use it too).
- **Reset a day** (development only): `delete from public.ai_usage_days where day = '…';` as the owner. The API's role can't delete rows.
- **Tests:** `.\.venv\Scripts\python.exe -m pytest tests\test_ai_budget.py -v`. Most need the local pgvector Postgres.

## Glossary

- **Ledger:** a running record of money spent.
- **Reservation:** money set aside before a payment is known exactly, corrected afterwards.
- **Atomic:** happens completely or not at all, with no other process seeing it half done.
- **READ COMMITTED:** Postgres's default isolation level. Each statement sees data committed before it began, and an `UPDATE` that waited on a row lock re-checks that row.
