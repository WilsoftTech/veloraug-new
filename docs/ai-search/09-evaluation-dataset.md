# AI search: the evaluation dataset

**Status:** Phase 9, written in December 2026. All 149 queries are drafted, including the Luganda ones. The owner reviewed and approved the 20 Luganda and mixed queries on 11 December 2026; the 129 English ones await approval. **No query has been graded yet:** grades must come from people (see below).
**Code and data:** [evaluations/semantic_search/](../../evaluations/semantic_search/) ([README](../../evaluations/semantic_search/README.md), [GUIDELINES](../../evaluations/semantic_search/GUIDELINES.md), [evaltool.py](../../evaluations/semantic_search/evaltool.py)), [test_evaluation_dataset.py](../../services/api/tests/test_evaluation_dataset.py)
**Plan:** [00-feasibility-audit.md](00-feasibility-audit.md), sections 9, 11 and 12.

---

## Why a dataset at all

Phase 10 must answer one question: **is hybrid search better than today's search for VeloraUG's viewers, and by how much?** Trying a few searches by hand can't answer it. You remember the ones that worked, and you test the kind of query you already expect to work.

The standard answer, used in search research since the 1990s, is a **test collection**:

1. a fixed set of **queries**, of every kind viewers type;
2. for each query, people's **relevance judgements** ("qrels"): which titles answer it, and how well;
3. a **metric** that scores a system's ranked list against those judgements.

Every system (today's lexical, improved lexical, vector only, hybrid) runs the same queries over the same catalogue. Their scores can then be compared fairly. This phase builds 1 and 2. Phase 10 builds 3 and runs the comparison.

---

## What is in v1

| | Tuning | Held-out | All |
| --- | --- | --- | --- |
| English queries | 77 | 52 | 129 |
| Luganda queries | 7 | 5 | 12 |
| Mixed Luganda–English queries | 5 | 3 | 8 |
| **Total** | **89** | **60** | **149** |

The audit planned about 120 queries to start. v1 has 129 English ones because each of 12 query types needs some in both sets.

**Query types**, so Phase 10 can report each separately (the audit asked for this):

| Type | Count | Example | What it tests |
| --- | --- | --- | --- |
| `exact_title` | 16 | *dunkirk* | The basics must not get worse |
| `partial_title` | 12 | *purge* | A word of a title |
| `misspelt_title` | 14 | *captian america* | Spelling: fuzzy matching should fix it, no AI needed |
| `punctuation_title` | 9 | *dont breathe* | Titles damaged by file names ("Don t Breathe", "InThe Lost Lands") |
| `vj` | 9 | *vj junior* | A VJ's list |
| `title_and_vj` | 6 | *jailer 2 shield* | One VJ's edition of a film |
| `genre_category` | 14 | *korean movies* | A kind of film |
| `descriptive` | 36 | *blind man fights burglars in his house* | What AI search is for |
| `character_person` | 7 | *ma seok-do* | Names inside synopses, or not there at all |
| `no_answer` | 6 | *harry potter* | Showing nothing rather than rubbish |
| `luganda` | 12 | *firimu ezitiisa* | Luganda queries against English text |
| `mixed_language` | 8 | *movies za vj ice p* | How viewers really type |

The three examples the app shows when AI search is on (Phase 8: *a funny family movie*, *action with car chases*, *a love story*) are in the set. If they work badly, we'll know before viewers do.

**The catalogue snapshot.** `catalogue.jsonl` lists production's 210 published editions on 11 December 2026 (not test editions). It holds each edition's id, title, VJ, year, genres and categories. Editions have the same ids on development and production (`copy_to_production.py` keeps them), so a grade means the same edition everywhere. Synopses are **not** committed: they are TMDB's text, and the labelling sheet reads them from the database when needed.

---

## Decisions in this phase

### 1. The queries are drafted, the grades are not

Claude, the AI assistant building AI search, drafted the 129 English queries from production's catalogue: real titles, real misspellings of them, and descriptions of real synopses. Writing queries is not judging. A query is just an input, and it is marked `"origin": "drafted"` so nobody mistakes it for something a viewer typed.

**Grading is judging, and it is left entirely to people.** `judgements.jsonl` is empty. The tool refuses grades from a judge named like a machine (`claude`, `gpt`, `auto`…), and the guidelines say not to use AI to grade. The audit's rule stands: judgements "can't be generated and then claimed as real". If an AI judged relevance here, Phase 10 would measure an AI against an AI's opinion.

A drafted query also needs the owner's approval (`approved_by`) before Phase 10 uses it. The owner may change or delete any query that doesn't sound like a VeloraUG viewer.

### 2. Luganda queries are drafted, then checked by a fluent speaker

The owner is a fluent Luganda speaker and the Luganda reviewer (decision D5). At the owner's request, Claude drafted the 12 Luganda and 8 mixed queries from an intent for each (for example "A scary film (horror)." became *firimu ezitiisa*). They are written the way viewers type on a phone: lower case, no tone marks, and English words where people mix them in (*movies za vj ice p*, *horror etiisa nnyo*).

The assistant isn't a fluent speaker, and a wrong Luganda query is worse than none: it would measure the wrong thing and look like evidence. So each one stays `"origin": "drafted"` and needed `"reviewed_by": "owner"` before Phase 10 could use it. The owner reviewed and approved all 20 as written on 11 December 2026.

The catalogue's text is all English (audit, section 9). Phase 10 will report Luganda results **separately**, and the app will only suggest Luganda descriptions if those results are good (Phase 8).

### 3. A tuning set and a held-out set

Phase 10 will choose settings: the similarity threshold, the fusion constant, the number of dimensions. Settings chosen by looking at a set of queries always look good **on those queries**. This is overfitting, and the same thing happens when a student memorises past exam papers.

So the queries are split once, now, before any system is run:

- **Tuning** (89): look at results freely, change settings, try again.
- **Held-out** (60): run **once**, at the end, with the settings already chosen. That figure is the honest one.

The split was made per type (two of every five queries go to held-out), so both sets have every type. After the held-out queries are approved and written, `freeze` stores a fingerprint of them in `manifest.json`. CI then fails if anyone changes them. To change them later, make `dataset/v2`.

The validator also refuses the same query text in both sets, after lower-casing and dropping punctuation. *DUNKIRK!!* and *dunkirk* count as the same query.

### 4. Grades 0–3, and blank is not 0

Graded relevance (rather than yes/no) is what nDCG uses (audit, section 14). For *evil dead burn vj junior*, VJ Junior's edition is a 3, VJ Emmy's edition of the same film is a 2, and Evil Dead II is a 1. A yes/no grade would lose that difference.

**Blank means not judged.** At about 200 titles, many queries have only one or two right answers, and a single grade can move a score (audit, section 11). Phase 10 will report, for each system, how many of its top 10 results had a grade at all. A system that finds titles nobody judged isn't wrongly marked down without anyone noticing.

### 5. Pooling: what a judge is shown

Judging all 210 titles for 129 queries is 27,000 grades. That's weeks of work. Search evaluations use **pooling** instead: judge only the titles some system might plausibly return.

`sheet` builds each query's pool from:

- a word-matching ranking (BM25) over titles, VJ, genres, categories and, with a database connection, synopses (top 15);
- the 5 titles closest in spelling, if they are close enough;
- every edition and part of the same film as those, so all VJs' editions get graded alike;
- for a VJ query, all of that VJ's editions.

Without synopses, the pools for all queries total 668 pairs. With synopses, description queries get fuller lists.

**Pooling's known weakness.** A pool built by word matching misses titles that only a meaning-based search would find. Those are exactly the titles AI search exists to find. Two things correct this:

1. **Judges add titles** they know answer the query, using `find` to get the id.
2. **Phase 10 deepens the pool.** Every system's top 10 for each query is checked, and any pair nobody has graded goes onto a new sheet before scores are final. `sheet` only lists pairs that judge hasn't graded yet, so this costs only the new pairs.

The sheet is sorted by title, with no rank and no system name. Otherwise a judge might be swayed by the knowledge that the "AI" found it.

### 6. Two judges for some queries, and agreement

Relevance is partly a matter of opinion. If two careful people disagree often, the guidelines are unclear and the scores are noise. The plan is for a second judge to grade about one query in five, without seeing the first grades. `stats` reports how often they agree and how often they are at most one grade apart. Below about 70% exact agreement, the guidelines should be improved before more grading.

---

## What the owner needs to do

These are the steps that need a person. Nothing here costs money or touches production, except a read-only connection for synopses.

1. **Approve the queries.** Read `queries-tuning.jsonl` and `queries-heldout.jsonl`. Edit or delete any query that doesn't sound like a viewer. Set `"approved_by": "owner"` on the rest. Add real searches viewers have told you about, with `"origin": "viewer"`. **Search never logs what viewers type** (Phase 7), so these can only come from what viewers say or send.
2. ~~Review the 20 Luganda and mixed queries~~ Done on 11 December 2026 (decision D5: the owner is the reviewer). More can be added at any time before the freeze.
3. **Grade the tuning set:** `sheet --split tuning --judge owner`, fill in Excel, `import`. About an hour.
4. **Second judge** for about 20% of queries.
5. **Grade the held-out set** the same way, then `freeze`.

Phase 10 can start on the tuning set as soon as step 3 is done.

---

## Tests and CI

[test_evaluation_dataset.py](../../services/api/tests/test_evaluation_dataset.py), 37 tests, no database needed:

- The committed dataset is valid, every type is in both sets, there are no grades, and the 20 Luganda and mixed queries carry the owner's review.
- The same query in both sets, an English query with no text, an unknown type or field, and approval by a machine are all refused.
- Bad grades are refused: 4, `"3"`, `true`, a machine judge, a real-looking name, an unknown edition or query, a placeholder query, a bad date, and grading the same pair twice. Two judges may grade the same pair, and agreement is computed.
- Freezing needs every held-out query ready. A frozen set can't change, but line endings don't count. Tuning queries may still change.
- Pools find misspelt titles, hold every VJ and part of a film, hold a VJ's whole list, and use synopses when they have them. Sheets skip placeholders and pairs already graded.
- Import adds only graded rows, refuses a machine judge or a bad grade without writing anything, and needs `--replace` to change a grade. The sheet opens in Excel with accents intact.
- A removed edition stays in the snapshot, marked.

CI's `api` job now also lints `evaluations/` and runs `evaltool.py validate` on every pull request.

---

## Debugging without an AI assistant

- **`validate` fails after editing a query file:** the message gives the file and line. A common cause is a missing comma or quote, since each line must be one JSON object.
- **"changed after it was frozen":** someone edited `queries-heldout.jsonl` after `freeze`. Undo the edit with git. If the change is really needed, copy the dataset to `dataset/v2`.
- **A title is missing from `find`:** it was published after the snapshot. Run `snapshot` with the database connection, then `validate`.
- **Excel shows odd characters:** open the CSV with Data → From Text/CSV and choose UTF-8. The sheet is written with a marker Excel normally recognises.
