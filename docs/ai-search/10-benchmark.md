# AI search: the relevance benchmark

**Status:** Phase 10, written in December 2026. The benchmark is built and tested. **It has no results yet:** no query is graded (Phase 9), and running it needs a database with migration 0033 and a development OpenAI key (decision D6). This document will gain a results section when it runs.
**Code:** [benchmark.py](../../evaluations/semantic_search/benchmark.py), [test_benchmark.py](../../services/api/tests/test_benchmark.py); dataset and grading in [09-evaluation-dataset.md](09-evaluation-dataset.md)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md), sections 11 and 12.

---

## What it compares

| System | What it is | Needs OpenAI |
| --- | --- | --- |
| `today` | Today's search, as viewers get it with AI search off (`viewer.list_editions`) | No |
| `lexical` | AI search's lexical mode: exact titles first, then *contains*, *trigram* (typos) and *words* (synopsis full-text), fused by RRF | No |
| `semantic-512`, `-768`, `-1536` | Semantic mode, the audit's "vector only": exact titles first, then nearest in meaning | Yes |
| `hybrid-512`, `-768`, `-1536` | Hybrid mode: lexical's lists plus meaning, fused by RRF | Yes |

Comparing `today` with `lexical` shows what fuzzy matching and full-text search give **without any AI**. Comparing `lexical` with `hybrid` shows what the embeddings add on top. The audit asked for exactly this split, so the AI isn't credited with a lexical fix.

### It measures the API's own code

Every system calls the API's functions: the same candidate SQL (`search.read_candidates`), the same ranking (`search.rank`), and the same Phase 5 guards (`Searcher.lookup`). A query shorter than 4 letters, or exactly a title or a VJ's name, isn't embedded in the benchmark either. The report counts how many queries were.

There is **one shortcut**. The distance between a query and a title is computed in Python from stored vectors, rather than by pgvector. It is the same cosine distance. This is what makes three sizes of vector comparable without indexing the database three times. A database test checks the shortcut: for five queries, in both AI modes, the benchmark's top 10 is identical to the API's.

### Dimensions

`text-embedding-3-small` can return shorter vectors (its `dimensions` option) that keep most of the meaning. Shorter vectors mean less storage and faster comparisons, and the audit asked whether 512 or 768 lose anything that matters here. The benchmark asks OpenAI for each size separately, exactly as production would.

---

## The metrics, with VeloraUG examples

All of them look at the **top 10**: the first screen of results.

**nDCG@10**, the main figure. Each result earns its grade's *gain* (2^grade − 1: a 3 earns 7, a 2 earns 3, a 1 earns 1). The gain is divided by log₂(position + 1), so results lower down count less. The total is divided by the best total possible for that query. 1.0 means the ideal order.

> *jailer*: four editions are graded 3 (two VJs, two parts each). A system showing all four in places 1–4 scores 1.0. Showing *Killers of the Flower Moon* first and then the four scores about 0.76: the right titles, one place lower each.

**Recall@10.** Of the titles graded 2 or 3, the share found in the top 10. *vj junior* has 9 relevant titles. A system showing 7 of them scores 0.78.

**MRR@10.** One divided by the position of the first title graded 2 or 3. For *dunkrik*, Dunkirk first scores 1, second scores 0.5, and missing scores 0.

**Judged@10.** The share of the top 10 that anyone graded. Unjudged titles count as 0 in the other metrics, so a system that finds good titles nobody graded looks worse than it is. Below 90%, the report says so, and the `pool` command makes a sheet of exactly those titles to grade. This is how the pooling bias of Phase 9 is corrected.

**Queries with nothing relevant** (*harry potter*) have no nDCG: perfect and useless answers would both score "undefined". They are reported separately, as how many results each system shows. Fewer is better.

### Is a difference real?

With about 80 graded queries, a difference of a few hundredths could be luck. The report gives, for each system against `today`:

- **better / worse / same:** on how many queries its nDCG went up, down or stayed the same. "+8% on average" means something different when 30 queries improved than when 2 improved a lot and 10 got worse.
- **a 95% interval** for the mean difference, by **bootstrap**. The queries are resampled with replacement 10,000 times, and the middle 95% of the resampled means is kept. If the interval includes 0, the data can't tell the systems apart. The random seed is fixed, so a report can be reproduced.

Each mean is shown with the number of queries behind it. The audit warned that at 200 titles a single grade can move a figure.

---

## Tuning and the held-out set

The tuning set is for choosing settings: the size of vector, and the minimum similarity (`--min-similarity 0.2 0.25 0.3` runs several at once). Look as often as you like.

The held-out set runs only with `--final`, and only after `evaltool.py freeze`. Both are enforced. It runs **once**, with the settings already chosen, and that figure is the one to quote. If it disappoints, the honest answer is the disappointing figure, not a new round of tuning.

---

## The release gate

From the audit (section 11), checked automatically in each report:

- **Hybrid nDCG@10 at least 10% above today's.**
- **No material regression on exact titles:** for `exact_title` and `punctuation_title` queries, the report counts how often the right title comes first and lists any query where today got it first and the system didn't.

The other gates (latency, errors, cost, exposure) belong to Phases 11 and 12.

---

## Running it

Nothing below has been run yet. Each step needs the owner's approval.

1. **A database.** Production's catalogue (for real synopses) with migration 0033 (for pg_trgm). Production doesn't have 0033, and development has only 7 published titles. The proposal is a temporary **Neon branch of production**: 0033 applied to the branch only, used as `veloraug_app`, deleted afterwards. That is how 0033 was tested in Phase 2. It costs a few minutes of branch compute.
2. **A development OpenAI key** (D6), in the terminal only.
3. **Grades** for the tuning set (Phase 9).

`Read-Host -AsSecureString` shows `*` as you type, in Windows PowerShell 5.1 and in PowerShell 7. Don't use `Read-Host -MaskInput`: it exists only in PowerShell 7, and 5.1 takes it as the prompt's text and shows what you type. That leaked a key on 24 Dec 2026.

```powershell
$env:VELORAUG_EVAL_DATABASE_URL = [Net.NetworkCredential]::new('', (Read-Host -AsSecureString "veloraug_app on the benchmark branch")).Password
$env:VELORAUG_OPENAI_API_KEY = [Net.NetworkCredential]::new('', (Read-Host -AsSecureString "development OpenAI key")).Password
services\api\.venv\Scripts\python.exe evaluations\semantic_search\benchmark.py run --split tuning --spend
services\api\.venv\Scripts\python.exe evaluations\semantic_search\benchmark.py pool --split tuning --judge owner
# grade work\tuning-owner-pool.csv, import it with evaltool.py, then run again
Remove-Item Env:VELORAUG_EVAL_DATABASE_URL, Env:VELORAUG_OPENAI_API_KEY
```

**Cost.** 210 title documents and about 150 queries, at three sizes: roughly 80,000 tokens, about **USD 0.002**. Without `--spend` the benchmark refuses to call OpenAI and prints the estimate instead. Vectors are kept in `work/embeddings/`, so later runs cost nothing. A run with no grades stops before embedding anything.

The report is written to `work/results-<split>-<time>.md`, with every query's ranking and scores in a `.json` beside it. `--provider mock` runs everything offline with meaningless vectors, to check the setup; its report says so in its first line.

---

## Tests

[test_benchmark.py](../../services/api/tests/test_benchmark.py), 27 tests:

- **Metrics:** ideal order scores 1 and worse orders less, only the top 10 counts, no nDCG/recall/MRR without a relevant title, recall and MRR count grades 2–3, the judged share, two judges' grades averaged and rounded down, a reproducible bootstrap interval that holds the mean, and paired wins and losses.
- **Money:** no paid call without `--spend`; the cost estimate is shown instead. Paid vectors are kept and never bought twice. Mock vectors aren't stored.
- **Held-out set:** refused without `--final`, and refused unfrozen.
- **Report:** today comparison, a lost exact title named, results shown for no-answer queries, the gate verdict, the mock warning, and the low-judged caution.
- **Database (10):** the shortcut ranks exactly as the API's SQL, for 5 queries in both AI modes.
- **A whole run** with mock vectors: ungraded queries left out, the guards decide as in the API (a title and a short query aren't embedded), hidden, stale and draft titles never appear, and pool pairs exclude graded ones.

`test_evaluation_dataset.py` gains one: `sheet` refuses a database that holds under 90% of the snapshot's titles, such as development.

---

## Debugging without an AI assistant

- **"no query in the tuning set is graded yet":** grade with `evaltool.py sheet` and `import` first.
- **"texts need …-dimension embeddings … Run again with --spend":** the vectors aren't stored yet. Check the cost it prints, then add `--spend`.
- **`function public.word_similarity does not exist`:** the database lacks migration 0033. Use the benchmark branch, not production.
- **The benchmark branch's revision.** `ai-search-benchmark-20261221` was migrated on 21 Dec 2026, when this migration was still numbered 0029, so its `alembic_version` reads `0029`: the AI search tables, without the media tables that are 0029–0032 on `main`. The benchmark never reads the revision. Don't run Alembic on that branch; make a new branch from production instead.
- **"edition … isn't in the catalogue snapshot"** (pool): a title was published after the snapshot. Run `evaltool.py snapshot`.
- **Figures look too low and Judged@10 is under 90%:** run `pool`, grade the new pairs, run again.
