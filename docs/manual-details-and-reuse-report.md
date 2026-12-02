# Manual details and reused artwork: report

Written on 2 December 2026, as Phase 3 of the plan for titles that TMDB doesn't have. Phase 1 is pull request #54. Phase 2 is #55, which is based on #54. This report is based on #55. **Nothing is merged or deployed.** The screens were checked with widget tests, not in a browser against a running API. Choosing a backdrop opens the browser's file chooser, which tests can't open, so that step is untested.

## Owner decisions this follows

| Question | Decision |
| --- | --- |
| A rating for typed-in titles | An **age rating**: All ages, 7+, 13+, 16+ or 18+. Admins set it. It never comes from TMDB and isn't labelled as TMDB's |
| What reuse copies | The details, poster and backdrop always. The description, trailer and categories **only when ticked**, and all are unticked at first |
| Which titles can be reused | **Published titles only**. Not drafts, hidden, test or deleted titles |
| The draft-to-publish workflow | **Unchanged**: the same steps, endpoints and publish checks. Everything new is an extra option |

## What is shared now

| Thing | Where it's stored | Shared by | How it gets shared |
| --- | --- | --- | --- |
| Details: title, year, description, genres, running time | `sources` | Every title that uses the same details row | TMDB details always were. Typed-in or TMDB details are now shared through **Use details from a published title** |
| Age rating (new, migration 0027) | `sources.age_rating` | The same titles as the details | It goes with the details. TMDB's refresh never changes it |
| Poster | `editions.poster_path` | Each title has its own path. After reuse, it is the **same R2 file** as the published title's | Reuse. It is only filled if the title has none, unless *Replace* is ticked |
| Backdrop, the title's own | `editions.backdrop_path` | The same as the poster | The same as the poster |
| Description, trailer and categories, the title's own | `editions`, `edition_categories` | **Copied** onto the title, not linked | Only when ticked |
| A series' episodes | `items` under one title | Every episode of that title, as before | Episodes already shared their title's poster and backdrop, so nothing changed |

**Nothing is uploaded twice.** A reused poster or backdrop keeps the published title's R2 path, such as `posters/<that title's ID>/…jpg`. The media gateway serves it to every title that uses it.

**Sharing is never forced.** If other titles share the details, changing the age rating asks whether to change it for all of them, or to give this title its own copy. The own copy is typed-in details: it no longer follows TMDB, and shows no TMDB rating. The details panel says how many other titles share the details.

## Is it safe to delete the title others borrowed from?

Yes. This was checked against every place that deletes, and tested end to end.

- **R2 images are never deleted.** No code, worker or script deletes anything under `posters/`. Only videos are removed when a title is deleted.
- **Details rows are kept while used.** Deleting rows happens in two places: the purge function (migrations 0015 and 0016) and the test-film cleanup in `editions.py`. Both keep a `sources` row that another title still uses, and the foreign key would refuse to delete it anyway.
- **The production copy script** (`scripts/copy_to_production.py`) copies a title's poster, its own backdrop (new in Phase 2) and its VJ's photo by their paths. A reused image is copied from the folder of the title that uploaded it.

One consequence: **an image that no title uses any more stays in R2**. This was already true before reuse. Each image is at most 2 MB.

## What reuse saves: run this yourself

The database stores image paths, not sizes. So the counts come from two read-only SQL files, and the sizes come from R2. Both SQL files run inside `begin transaction read only … rollback`, so they can't change anything. Both were checked against a local test database with sample titles.

### 1. Counts

```sh
psql "$DATABASE_URL" -f docs/manual-details/reuse-savings.sql
```

[`reuse-savings.sql`](manual-details/reuse-savings.sql) answers three questions:

1. **Which details are shared now**, and by how many titles each.
2. **How many posters and backdrops were reused** instead of uploaded. Before Phase 2 is used, both are 0.
3. **What reuse could have saved on the titles already published.** It groups titles of the same kind whose details have the same title, ignoring case and spacing. Every own upload after the first in a group is counted as avoidable, and a **total** row sums them.

   This is an estimate. It misses a VJ's title whose details have another spelling. It counts two different films with the same name as one.

### 2. Size in R2

```sh
psql "$DATABASE_URL" -qAt -f docs/manual-details/avoidable-images.sql > avoidable.txt
cd services/api
.venv/Scripts/python -c "
from scripts.check_r2 import load_env_file
from app.media_publisher import R2Settings, R2Store
load_env_file()
store = R2Store(R2Settings())
paths = [line.strip() for line in open('../../avoidable.txt') if line.strip()]
size = sum(store.client.head_object(Bucket=store.bucket, Key=p)['ContentLength'] for p in paths)
print(len(paths), 'images,', round(size / 1048576, 1), 'MB')
"
```

[`avoidable-images.sql`](manual-details/avoidable-images.sql) lists the avoidable images, one R2 path a line. The Python step only asks R2 for each file's size (`head_object`), using the keys in `services/api/.env.r2`. Set `VELORAUG_R2_BUCKET` to `veloraug` for production's bucket, or `veloraug-dev` for development's.

**What the numbers mean.**

- **R2 space and upload time:** the saving is real but small. Posters and backdrops are capped at 2 MB each, so even 100 avoidable images are at most 200 MB.
- **Database:** each image costs one short path either way. Reuse saves a whole `sources` row per title, and the admin's time typing the details in again.

## How to undo each phase

Neither phase has a switch to turn off. Each is undone by reverting its pull request. Revert Phase 2 before Phase 1, since Phase 2 is built on it.

### Phase 2 (#55): reuse

- **No migration.** Reverting the code is enough.
- **Titles that already share details keep working on the old code.** Sharing details was allowed from migration 0010. The old movie-only "Use details from another movie" did the same for movies.
- **Reused poster and backdrop paths stay valid.** The image check accepts any `posters/<ID>/…` path.
- **To stop one title sharing,** open it and do any of these:
  - choose TMDB again, or type its details in
  - upload its own poster or backdrop
  - with Phase 2 still in place, change its age rating and pick **Own copy for this title**.

### Phase 1 (#54): typed-in extras and the age rating

- **Revert the code, and leave migration 0027 in place.** The `age_rating` column is optional and the old code ignores it, so viewers simply stop seeing the badge. As for every migration here, **never downgrade a hosted database**: the downgrade drops the column and every age rating set.
- **To remove one age rating,** choose **Not set** on the title and save.
- **Typed-in trailers and backdrops** are the title's own, the same fields the Library already edits. They stay, and the Library can clear them.

## Checks

| | Phase 1 (#54) | Phase 2 (#55) |
| --- | --- | --- |
| API tests, local Postgres | 1000 passed, 4 skipped | 1019 passed, 4 skipped |
| `ruff check` | Clean | Clean |
| Flutter `analyze` | No issues | No issues |
| Flutter tests | 768 passed | 774 passed |
| Migration | 0027 upgrades, downgrades and upgrades again | None |

`ruff format --check` fails on `app/pass_routes.py`. That failure is already on main, and neither phase touches the file.

## Not done

- **Not checked in a browser or against Neon.** That includes choosing a backdrop in the typed-details dialog and in New Draft.
- **Draft titles can't be reused,** as decided. A film's Part 1 must be published before Part 2 can share its details.
- **Images no title uses any more stay in R2,** as before. Cleaning them up would need a sweep that checks every title's poster and backdrop first. Not proposed now, given the 2 MB cap.
