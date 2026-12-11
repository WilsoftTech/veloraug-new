# AI search: hybrid search

**Status:** Phase 4, written in December 2026. Off by default. Nothing runs until `VELORAUG_SEMANTIC_SEARCH_ENABLED` is on.
**Code:** [app/search.py](../../services/api/app/search.py), [app/viewer_routes.py](../../services/api/app/viewer_routes.py) (`list_editions`), [tests/test_search.py](../../services/api/tests/test_search.py)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md), sections 4 and 12

---

## What changes for viewers

The Flutter app still calls `GET /api/v1/editions?q=…`, with the same parameters and the same answer. Only **which titles come back, and in what order**, changes, and only when the switch is on. Old Android builds need no update.

| `VELORAUG_SEMANTIC_SEARCH_ENABLED` | `VELORAUG_SEMANTIC_SEARCH_MODE` | What answers `q` | Asks OpenAI? | Needs the key? |
| --- | --- | --- | --- | --- |
| `false` (default) | (any) | `viewer.list_editions`, **exactly as before** | No | No |
| `true` | `lexical` | Exact tier, then contains + trigram + words | No | **No** |
| `true` | `semantic` | Exact tier, then meaning | Yes | Yes |
| `true` | `hybrid` (default) | Exact tier, then contains + trigram + words + meaning | Yes | Yes |

**Rolling back is one setting:** `VELORAUG_SEMANTIC_SEARCH_ENABLED=false` and a restart give today's search back exactly. No migration and no app update are needed.

Browsing with no `q` is never touched, in any mode.

---

## The five lists

Search builds up to five ranked lists of candidates, then merges them. Each list is good at one kind of query and poor at the others. That is the whole idea of hybrid search.

| List | Finds | Example query → title | Built with |
| --- | --- | --- | --- |
| **exact** | The query *is* a title or a VJ's name | `fast x` → Fast X; `emmy` → VJ Emmy's titles | Normalised equality |
| **contains** | The query inside a title or VJ name: **today's search** | `fast` → Fast X | `LIKE '%fast%'` |
| **trigram** | Titles that *look like* the query | `prisn break` → Prison Break Out; `spiderman` → Spider-Man | `pg_trgm` |
| **words** | The query's words in the synopsis, genres and categories | `brothers escaping` → "Two brothers escape from…" | Postgres full-text search |
| **meaning** | Titles that *mean* something close, sharing no words | `a daring jailbreak` → Prison Break Out | pgvector, the indexer's embeddings |

### exact: always first

The query and each name are compared after **normalising** both: lower case, and every run of characters that aren't letters or digits made one space. So `Spider Man`, `spider-man` and `SPIDER  MAN` are all equal.

- **Title matches** (the shown title, TMDB's title or the original title) come first.
- **VJ matches** come next: the VJ's name, or the name without its "VJ " prefix. So `emmy`, `VJ Emmy` and `vj-emmy` all put VJ Emmy's titles at the top.
- Within each, newest first.

This tier is what the audit's release gate "no exact-title regression" rests on. However the other lists score, typing a title puts that title first, in every mode. A test proves it for all three modes.

### contains: today's search, kept

The same `LIKE` on titles and VJ names as before, in the same order: titles starting with the query first, then alphabetically. Keeping it as one list means hybrid search **can't lose** a title today's search finds. It can only add titles and change the order.

### trigram: typos and punctuation

A **trigram** is three letters in a row. `pg_trgm` splits text into trigrams, with spaces at the edges: `fast` becomes `"  f"`, `" fa"`, `fas`, `ast`, `st `. Two texts that share most of their trigrams look alike, even with a letter missing.

`word_similarity(query, title)` measures, from 0 to 1, how much of the query appears somewhere in the title. The best of the shown title, TMDB's title and the VJ's name counts. A title is kept at **0.5 or more** (`TRIGRAM_MIN`). pg_trgm's own default is 0.6; a little lower lets dropped letters through.

Measured on Postgres 18 with pg_trgm 1.6:

| Query | Title | word_similarity | Kept? |
| --- | --- | --- | --- |
| `prisn break` | prison break out | 0.67 | Yes |
| `spiderman` | spider-man | 0.62 | Yes |
| `kabak` | kabaka | 0.83 | Yes |
| `avngers` | avengers: endgame | 0.55 | Yes |
| `fsat x` | fast x | 0.29 | **No** |

**A known limit:** swapping two letters in a short word (`fsat`) breaks most of its trigrams. Trigrams are good at missing and extra letters, and poor at swapped ones in words under about 6 letters. A test records this, so a later change that fixes it is noticed.

### words: full-text search

Postgres turns each title's synopsis, genres and categories into a **tsvector**: a sorted list of word stems. The query becomes a **tsquery**.

```
to_tsvector('english', 'Two brothers escape from a jail')
  → 'brother':2 'escap':3 'jail':6 'two':1

plainto_tsquery('english', 'brothers escaping')  →  'brother' & 'escap'
```

- **Stemming** cuts words to a common root, so `escaping`, `escaped` and `escape` all match `escap`.
- **Stop words** (`the`, `a`, `about`, `from`) are dropped. Without this, `a movie about the war` would match every synopsis through `the` and `a`.
- **Any word, not all.** `plainto_tsquery` joins words with `&` (all must match). A viewer describing a film uses words the synopsis doesn't, so the code swaps `&` for `|` (any may match). This is safe: `plainto_tsquery`'s output is always well formed, and the viewer's text never becomes tsquery syntax.
- **Ranked** with `ts_rank_cd`, which rewards matched words that are close together, divided by the document's length (normalisation 1) so a long synopsis doesn't win by size.

**Decision: `english`, not `simple`.** The audit proposed the `simple` configuration (no stemming, no stop words). Once the list is "any word", `simple` makes every synopsis containing `the` a match. Titles and VJ names, which stemming would harm, aren't in this list: trigram and contains read them as they are. Phase 10 measures `english` against `simple`. `FTS_CONFIG` in the code is the one place to change.

Category data is inconsistent today ("india", "Indian", "Indian Movie"). Stemming doesn't fix that: it is an admin task, noted in the audit.

### meaning: the embeddings

The query is embedded with the same model as the catalogue (Phase 1), and every indexed title's vector is compared with it (Phase 3's rows):

```sql
d.embedding <=> query_vector      -- cosine distance: 0 same meaning, 1 unrelated
```

- **Nearest first.** A title is kept when its **cosine similarity** (1 − distance) is at least `VELORAUG_SEMANTIC_SEARCH_MIN_SIMILARITY`, **0.25** by default.
- Without a floor, "meaning" always returns the 50 nearest titles, even for nonsense, because something is always nearest. **0.25 is a first guess.** OpenAI's small model typically scores related texts from about 0.3 to 0.6 and unrelated ones below about 0.2. Phase 10 sets it from real queries.
- **Only rows with the query's model and length are compared.** The comparison sits inside a `CASE` that checks `status`, `model` and `dimensions` first. pgvector raises an error when two vectors' lengths differ, so a single row left from an old model would otherwise fail every search, not just rank badly ([02-database-design.md](02-database-design.md#decision-a-vector-column-with-no-fixed-length)). A test stores a 64-length vector from "another model" and checks that search still works.
- **An exact scan, no index.** Every candidate's distance is computed. At about 200 titles × 1,536 numbers that takes well under a millisecond, and it is exact. See the audit for when an HNSW index becomes worth it (about 20,000 titles).

---

## Merging the lists: Reciprocal Rank Fusion

The lists measure different things: a cosine distance, a trigram similarity, a `ts_rank_cd` score, a yes or no for `LIKE`. They aren't on one scale, and putting them on one ("calibration") is fiddly and fragile.

**Reciprocal Rank Fusion** (Cormack, Clarke and Büttcher, 2009) ignores the scores and uses only **places**. A title in place *r* of a list (counting from 1) gets `1 / (k + r)` from that list, and its score is the sum over the lists it is in. Here `k = 60`, the value from the paper (`RRF_K`).

A worked example, query `brothers escaping`:

| Title | contains | trigram | words | meaning | Score |
| --- | --- | --- | --- | --- | --- |
| A | 1st | | | | 1/61 = 0.0164 |
| B | | | 1st | 2nd | 1/61 + 1/62 = 0.0325 |
| C | | | 2nd | 1st | 1/62 + 1/61 = 0.0325 |

B and C, found by two lists each, beat A, found first by one. B and C tie, so the newer one comes first.

**Why k = 60?** With `k` small, first place counts far more than second (k = 1: 1/2 against 1/3). With `k = 60` the difference is gentle (1/61 against 1/62), so **agreement between lists matters more than winning one list**. That suits five lists of different quality.

**Ties** go to the newest published title, then to the edition ID, so the order never depends on how the database happened to return rows.

### The full ranking

```
exact tier (titles, then VJs; newest first)
then every other candidate, by RRF score (newest first on a tie)
```

---

## Pages

Every candidate is ranked, at most about 250 (50 from each list), and then the page is cut with `offset` and `limit`. The same query asked for page 2 ranks the same candidates the same way, so **a page never repeats or skips a title** while the catalogue is unchanged. A test checks that pages of 2 joined together equal the whole answer.

---

## One request, step by step

1. **Rate limit:** the existing 300 searches a minute (unchanged).
2. **The query's vector**, before any database connection is taken, so no connection waits on OpenAI (`Searcher.query_vector`). None, with no call made, when:
   - the mode is `lexical`;
   - the query is shorter than `VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH` (4);
   - the provider fails for any reason: timeout (1.5 s, no retry), refused key, rate limit, no credit. It logs only the error's code.
3. **One SQL query** in `Database.anonymous()` (`read_candidates`). It computes all five measures for every published, servable title within the filters, and returns those any list could use.
4. **Ranking in Python** (`rank`): build the lists, the exact tier, RRF, ties.
5. **The page**, shaped as the same `EditionPage` as before. No score is exposed.

**When OpenAI fails, viewers still get an answer.** Without a vector, `semantic` and `hybrid` answer exactly as `lexical` does, with HTTP 200. A test makes the provider time out and checks the answer.

---

## Who can see what

Nothing here relaxes row-level security:

- The query runs as `veloraug_app` through `Database.anonymous()`. That role sees **published editions only**, and `search_documents` rows only for those (0029's policy).
- `_SERVABLE`, the rule that hides a TMDB title whose copy is too old, applies to every list.
- The kind, VJ, language, genre and category filters apply to every list, not just to "contains".

The tests build the worst case: a title **hidden after it was indexed**, so its row and vector are still stored (the test checks that they are). Then they search for it in all three modes, by exact title, by synopsis words and by meaning, with the meaning floor at 0, beside a stale TMDB title and a draft. None of the three ever appears.

**Injection:** the query, its LIKE patterns and its vector are always parameters. The vector is cast with `::public.vector` and is never written into SQL. A test runs `%`, `_`, `'`, `\`, `& | ! : *` and `'; drop` through every mode.

**The query is never logged or kept** here. The one log line, on a fallback, holds the error's code only. A test checks this.

---

## Settings

| Variable | Default | Phase 4 meaning |
| --- | --- | --- |
| `VELORAUG_SEMANTIC_SEARCH_ENABLED` | `false` | On: `app/search.py` answers `q`. Off: today's search, unchanged |
| `VELORAUG_SEMANTIC_SEARCH_MODE` | `hybrid` | `lexical`, `semantic` or `hybrid` |
| `VELORAUG_SEMANTIC_SEARCH_MIN_LENGTH` | `4` | Shorter queries aren't embedded |
| `VELORAUG_SEMANTIC_SEARCH_MIN_SIMILARITY` | `0.25` | **New.** The meaning list's floor |
| `VELORAUG_OPENAI_API_KEY` | None | Now needed only when the indexer is on, or search is on in `semantic` or `hybrid` |

**`lexical` needs no key.** The audit's decision D3 called trigram and full-text search "a free gain that also benefits viewers when AI is off". The settings now allow that: search on in `lexical` mode starts without an OpenAI key and never contacts OpenAI.

---

## What Phase 4 doesn't do yet

These are later phases. **Don't switch search on in production in `semantic` or `hybrid` mode before Phase 5 is done and the privacy policy is updated** (audit, section 8).

| Missing | Why it matters | Phase |
| --- | --- | --- |
| Query cache | Each search for the same words pays again (a tiny amount) and waits again | 5 (done: [05-query-guards.md](05-query-guards.md)) |
| Circuit breaker | During an outage, every search waits the full 1.5 s before falling back | 5 (done) |
| Title bypass | `fast x` is embedded although the exact tier answers it | 5 (done) |
| Personal-pattern filter | A query holding an email or a phone number would be sent to OpenAI | 5 (done) |
| Budget enforcement | Only the process's own counter, no hard stop | 6 |
| Log events, correlation ID, contract tests | — | 7 (done: [07-events-and-contract.md](07-events-and-contract.md)) |
| A tuned similarity floor, and `english` against `simple` | 0.25 is a guess | 10 |
| Latency under load | One SQL query and an exact scan should be milliseconds; not yet measured | 11 |

**Everything was tested with the mock provider only.** Its vectors come from shared words, not meaning, so the tests prove the ranking, fallbacks and access rules, not whether results are good. Nothing has been sent to OpenAI.

The route change is already in this phase, behind the switch, because the access tests need to run through the real endpoint. Phase 7 adds the logging and contract tests around it.

---

## Trying it locally

With the local pgvector Postgres from the API README, and 0029 applied:

```powershell
# Improved search, no AI, no key:
$env:VELORAUG_SEMANTIC_SEARCH_ENABLED = 'true'
$env:VELORAUG_SEMANTIC_SEARCH_MODE = 'lexical'
```

Then `GET /api/v1/editions?q=prisn%20break`. For `hybrid`, the indexer must have built the embeddings first ([03-embedding-pipeline.md](03-embedding-pipeline.md#applying-it-on-development)), and a development key is needed (decision D6).

---

## Debugging without an AI assistant

- **Is AI search on?** No endpoint shows the settings: check `/opt/veloraug/env/api.env` on the server. In code, `app.state.searcher` is `None` when it is off.
- **Why did a title come first?** Run the measures yourself, as the owner, on a development branch:
  ```sql
  select e.display_title,
         public.word_similarity('prisn break', lower(e.display_title)) as trigram,
         ts_rank_cd(to_tsvector('english', coalesce(e.overview, s.overview, '')),
                    replace(plainto_tsquery('english', 'prisn break')::text,
                            ' & ', ' | ')::tsquery, 1) as words
  from public.editions e join public.sources s on s.id = e.source_id
  order by trigram desc limit 10;
  ```
- **Is meaning used at all?** If no title has an indexed row for the current model and length, "meaning" is empty and hybrid answers as lexical. Check with `python -m app.search_index status`.
- **A search fails with "different vector dimensions":** a comparison escaped the `CASE` guard. That is a bug: the test `test_rows_of_another_model_or_length_are_ignored` should catch it.
- **Logs:** `veloraug.search` logs `Search fell back to lexical: <code>`. `veloraug.embeddings` logs each failed request.
- **Tests:** `.\.venv\Scripts\python.exe -m pytest tests\test_search.py -v`. The ranking tests need no database. The rest need the local pgvector Postgres.

## Glossary

- **Lexical search:** matching the letters and words typed.
- **Semantic search:** matching meaning, through embeddings.
- **Hybrid search:** both, merged.
- **Trigram:** three letters in a row. Shared trigrams measure how alike two spellings are.
- **Stemming:** cutting a word to its root, so word forms match.
- **tsvector / tsquery:** Postgres's forms of a document's and a query's words, for full-text search.
- **Cosine distance:** 1 − cosine similarity. 0 means the same direction (meaning), larger means further apart.
- **Reciprocal Rank Fusion (RRF):** merging ranked lists by adding 1 / (k + place).
- **Exact tier:** titles the query names exactly, always shown before everything else.
