# AI search evaluation dataset

Queries and human relevance grades used to measure VeloraUG's search: today's lexical search, improved lexical search, vector search and hybrid search (Phase 10). The background and the reasons for each choice are in [docs/ai-search/09-evaluation-dataset.md](../../docs/ai-search/09-evaluation-dataset.md). How to grade is in [GUIDELINES.md](GUIDELINES.md).

## Files

```
evaluations/semantic_search/
  evaltool.py                 checks the dataset, makes labelling sheets, imports grades
  GUIDELINES.md               how to grade
  dataset/v1/
    manifest.json             version, catalogue snapshot date, held-out freeze
    catalogue.jsonl           the editions the grades refer to (no synopses)
    queries-tuning.jsonl      queries used to tune search
    queries-heldout.jsonl     queries kept aside for the final verdict
    judgements.jsonl          grades, one per query, edition and judge
  work/                       your labelling sheets (ignored by git)
```

### A query

```json
{"id": "q081", "text": "blind man fights burglars in his house", "type": "descriptive",
 "language": "en", "intent": "Story: burglars break into a blind man's home and he fights back.",
 "origin": "drafted", "approved_by": null, "reviewed_by": null}
```

- `type`: one of `exact_title`, `partial_title`, `misspelt_title`, `punctuation_title`, `vj`, `title_and_vj`, `genre_category`, `descriptive`, `character_person`, `no_answer`, `luganda`, `mixed_language`.
- `language`: `en`, `lg` (Luganda) or `mixed`.
- `origin`: `drafted` (written during Phase 9, before any viewer data), `owner`, `reviewer` or `viewer` (a real search a viewer told you about). Search never logs what viewers type, so `viewer` queries come only from what they say or send.
- `approved_by`: who checked a drafted query is realistic. Drafted queries aren't used until approved.
- `reviewed_by`: the fluent reviewer who checked a Luganda or mixed query.
- `text: null`: a Luganda or mixed slot waiting for the reviewer to write it. (All v1 slots have been drafted and reviewed.)

### A judgement

```json
{"query_id": "q081", "edition_id": "355bc672-…", "grade": 3, "judge": "owner", "judged_on": "2026-12-14"}
```

An optional `note` may follow.

## Commands

Run from the repository root with the API's Python:

| Command | What it does |
| --- | --- |
| `validate` | Checks every rule. CI runs it on each pull request |
| `stats` | Counts by type and set, what is still needed, and agreement between judges |
| `find "words"` | Looks up an edition's id by title or VJ words |
| `sheet --split tuning --judge owner` | Writes `work/tuning-owner.csv` with the pairs that judge hasn't graded yet |
| `import work/tuning-owner.csv --judge owner` | Adds the graded rows. Blank grades are skipped. `--replace` changes earlier grades |
| `snapshot` | Refreshes `catalogue.jsonl` from the database. Removed editions stay, marked `removed` |
| `freeze` | Fixes the held-out set. Any later change to it fails validation |

`sheet` and `snapshot` read the catalogue (and, for `sheet`, synopses) from `VELORAUG_EVAL_DATABASE_URL`. Set it in the terminal only, to the **veloraug_app** connection of production, which sees published titles only. Both commands only read. `sheet --no-database` works without it but can't use synopses, so description queries get thin lists.

```powershell
$env:VELORAUG_EVAL_DATABASE_URL = [Net.NetworkCredential]::new('', (Read-Host -AsSecureString "veloraug_app connection")).Password
services\api\.venv\Scripts\python.exe evaluations\semantic_search\evaltool.py sheet --split tuning --judge owner
Remove-Item Env:VELORAUG_EVAL_DATABASE_URL
```

Open the CSV in Excel, fill in `grade` (and `note` where useful), save it as CSV, then import it.

## The benchmark (Phase 10)

`benchmark.py` scores today's search, lexical, semantic and hybrid against the grades. It needs a database with migration 0033 and, for the AI systems, `VELORAUG_OPENAI_API_KEY`. It calls OpenAI only with `--spend`. See [docs/ai-search/10-benchmark.md](../../docs/ai-search/10-benchmark.md).

| Command | What it does |
| --- | --- |
| `benchmark.py run --split tuning` | Writes `work/results-tuning-<time>.md` and `.json` |
| `benchmark.py pool --split tuning --judge owner` | A sheet of every system's top 10 not graded yet |
| `benchmark.py run --split heldout --final` | The final verdict: only once frozen |

## Rules the validator enforces

- Query ids are unique. No query text appears twice anywhere, after lower-casing and dropping punctuation, so a held-out query can't leak into tuning.
- Only Luganda and mixed queries may wait for text.
- Grades are whole numbers 0 to 3, given by a person with a role name. A judge or approver whose name looks like a machine is refused.
- Every judged edition is in `catalogue.jsonl`. Every judged query has text. One grade per judge per pair.
- Once frozen, the held-out queries can't change. Make `dataset/v2` instead.
