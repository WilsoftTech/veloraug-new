# Media lifecycle: final readiness report

The brief's closing report (section 16), for the owner and anyone reviewing the work before it is deployed. Dated 1 December 2026.

## Readiness: READY WITH CONDITIONS

**The code in PRs #32–#45 is ready to deploy**, through the staged rollout in [PRODUCTION_ROLLOUT.md](../operations/PRODUCTION_ROLLOUT.md), once the conditions below are met. It is tested at three levels:
- the automated suite: 1,060 passed and 7 skipped on Windows, and all 253 media tests on Linux;
- a security review of 17 items;
- 16 kill, outage and load scenarios on a local stand-in for production, all passing.

**Production as it runs today is not ready for bulk uploads.** None of this is deployed. The server still runs the code the audit rated **CRITICAL STORAGE RISK**:
- conversions starve publishing and removal;
- uploads aren't checked against free disk;
- a full disk marks films `failed` one after another.

The conditions:
1. **Deploy in stages, with approval at each.** Take a Neon backup branch before each migration (0022 and 0029–0032). Each stage has its own checks and a way back.
2. **Deploy while the worker is idle.** The first deploy carries Stage W's checks, but runs them against the old worker. Until that deploy, the old worker is killed mid-film.
3. **Turn on protection deliberately.** Admission starts in `observe` mode and cleanup starts disabled. Admission only refuses uploads once Stage I sets it to `enforce`, and cleanup is turned on one category at a time (Stage F).
4. **Accept that the queue has no backup copy.** Every film waiting to convert exists only on the 500 GB media volume, which has no backup, until it is published. Originals are deleted once published, by your decision of 29 November. That is unchanged.
5. **Measure on the server before tuning.** Two numbers are measured only on x86 or estimated:
   - publishing with 8 uploads at once (#41);
   - limiting x264 to 3 threads.

   Neither should be counted on until it is measured on the ARM server.

## What was wrong

From the audit ([MEDIA_STORAGE_AUDIT.md](MEDIA_STORAGE_AUDIT.md)), 28–29 November 2026. The boot disk was 89% full, 95% of it tusd's upload folder. There was no leak: five things together filled the disk.

1. **Films arrived faster than they converted:** 2.4 an hour against 1.27. Each queued original was the only server-side copy.
2. **Uploads weren't checked against free disk.** 57 open uploads had declared 102 GB against 25 GB free.
3. **Publishing and removal waited behind conversions,** so during bulk uploads they never ran. 26.9 GB of converted films and deleted drafts sat on disk.
4. **Abandoned uploads were never cleaned up.**
5. **A full disk failed films one after another.** The watchdog's "output limit" message also covered "out of disk". Each film was marked `failed` for good, and the worker went straight to the next (audit §14.2).

Media has since moved to a 500 GB volume, which removed the immediate pressure. It did nothing about these five causes.

## Before and after

| | Before (production today) | After (PRs #32–#45) |
| --- | --- | --- |
| Order of work | Convert first; publish and remove only when nothing is waiting | Remove, then publish, then convert, with a cap so conversions still move |
| Retries | Held in memory; lost on restart | Held in the database (migration 0022), with back-off; a set number of attempts, then `failed` with the reason |
| Disk full mid-conversion | The film is failed for good; the next one fails too | The film waits, uncounted, until there's space. It works in production only with F1, below |
| Worker restarts | No leases. Work could be lost or double-claimed | Leases; interrupted work is put back. On a deploy, the work is handed back in seconds (#44) |
| Publishing | Sizes checked | Every object checked: MD5 or read-back ranges, SHA-256, the listing compared, playlists complete (#33). 8 files sent at once (#41) |
| Upload admission | None | Free disk, uploads still owed and the conversion workspace counted under a lock, with a 100 GiB reserve and a pause switch (#34) |
| Local cleanup | None | Classifies every file. Dry run by default, disabled unless enabled, one named category at a time, every action recorded (#35) |
| Monitoring | Logs only | 13 storage and transcoding alerts by email, and a watchdog for a silent worker (#36) |
| Admin | No storage view | Admin → Storage: disk, trend, queue, alerts, films, cleanup requests (#37) |
| Media volume missing | Writes would fill the boot disk | The worker stops and touches nothing until it's back (#32, #39) |
| R2 | Unchecked after publishing | A read-only comparison of the database with the bucket (#40). Deletion is limited to one original's folder (#43) |
| Containers | Worker, hooks and tusd at Docker's defaults | Read-only, no Linux capabilities, no privilege gain, memory and process limits (#43) |
| Deploys | Kill whatever is in progress | Check first; wait for the worker, or hand its work back (#44) |

## The milestones

All are stacked PRs, open and unmerged. Merge them in order.

| PR | What |
| --- | --- |
| #32 | Milestone 1: leases, persisted retries, failure codes, disk-full deferral, volume guard, cleanup first. Migration 0022 |
| #33 | Milestone 2: verification of every published object |
| #34 | Milestone 3: disk-aware upload admission and pause. Migration 0029 |
| #35 | Milestone 4: safe local cleanup, disabled by default. Migration 0030 |
| #36 | Milestone 5: email alerts and the watchdog. Migration 0031 |
| #37 | Milestone 6: Admin → Storage. Migration 0032 |
| #38 | Rollout plan, and capacity and cost planning |
| #39 | The server's storage guard, kept in `infra/storage` |
| #40 | Read-only database-to-R2 comparison |
| #41 | Parallel uploads to R2 |
| #42 | FFmpeg benchmarks (brief Phase 7) |
| #43 | Security review and test coverage (Phases 10 and 11) |
| #44 | Safer deploys |
| #45 | Recovery tests on a local stand-in (plan Phase 8), and the two bugs they found |

**Brief phases:** Phases 0–2 and 4–12 are done; Phase 13's plan is written, but carrying it out needs your approval. Phase 3, holding queued originals in R2, isn't built, by your decision of 29 November 2026. Without it, the media volume stays the limit on how many films can wait to convert. Admission keeps that limit from being overrun, but doesn't raise it.

## Changes

**Size:** 76 files changed, about 17,800 lines added and 240 removed, in 24 commits. Most of it is tests and documentation.

**Code:** in `services/api/app/`:
- `media_worker.py`, `media_publisher.py`, `media_converter.py` and `media_hooks.py`, changed;
- new: `media_admission.py`, `media_cleanup.py`, `media_alerts.py`, `media_ops.py`, `media_reconcile.py` and `admin_media.py`;
- the Admin → Storage screens in the client.

**Infrastructure:**
- `infra/compose.prod.yaml` and `compose.local.yaml`: container lockdown, the watchdog, and the worker's stop grace period;
- `infra/deploy.sh` media checks, and `infra/media_activity.py`;
- `infra/storage/`, the server's volume guard;
- `infra/staging/`, local only.

**Database:** five migrations, 0022 and 0029–0032. All add tables, columns and functions; none drops or rewrites data. The older code ignores what they add, so rolling back the code needs no database change. Never run `alembic downgrade` on Neon: restore the backup branch only if a migration itself went wrong.

**Configuration:** new settings, all with safe defaults, each documented in [MEDIA_STORAGE_RUNBOOK.md](../operations/MEDIA_STORAGE_RUNBOOK.md):
- `VELORAUG_MEDIA_*` for the worker: leases, attempts, back-off, reserves, upload threads, the volume marker;
- `VELORAUG_MEDIA_ADMISSION_*`, for admission;
- `VELORAUG_MEDIA_CLEANUP_*`, for cleanup;
- `VELORAUG_ALERT_*`, for alert thresholds and SMTP.

Nothing in authentication, subscriptions, payments or playback changed. Their tests all pass.

## Security

From [MEDIA_SECURITY_REVIEW.md](MEDIA_SECURITY_REVIEW.md). The brief's 17 items are each protected and tested. Two gaps were fixed:

- **S1.** R2 deletion now refuses anything but one original's folder. A missing ID could otherwise have emptied the bucket.
- **S2.** The worker, which holds the R2 keys, now runs with the same lockdown as the converter. The hook listener and tusd do too.

**What remains:**
- **Admission only observes until Stage I.** Until then, uploads that would overfill the disk are logged, not refused.
- **An upload key is a bearer secret.** Whoever holds it can upload one file of up to 50 GB.
- **The R2 token can delete anything in the bucket.** R2 can't limit a token to one folder, so the check in code (S1) is the only limit.
- **FFmpeg's own bugs** remain a risk. The converter's isolation limits what one could reach.
- **The API and upload-proxy containers aren't locked down.** They're outside this brief.

## Test results

| Suite | Result |
| --- | --- |
| Full suite, Windows | 1,060 passed, 7 skipped. The 7 need Linux |
| Media tests, Linux in Docker | 253 passed, none skipped |
| Recovery scenarios, local stand-in | 16 of 16 pass ([STAGING_RECOVERY_TESTS.md](../operations/STAGING_RECOVERY_TESTS.md)) |
| Lint | `ruff check` passes; `shellcheck` clean on `deploy.sh` |

- **Coverage:** all 35 required scenarios have tests ([MEDIA_TEST_COVERAGE.md](MEDIA_TEST_COVERAGE.md)).
- **Intermittent failures:** the download tests failed once in a full run (2 tests) and passed on every rerun.
- **What's checked by hand:** the players on web and Android were last checked by hand; the stand-in decodes every published file with FFmpeg instead.

**What the recovery tests found.** They ran the real images, killing tusd, the worker and the converter at each stage, and stopping the store and the database. They found two bugs the unit tests couldn't:

- **F1. In production, the worker has never caught the converter's errors by their type.**
  - **Why:** `python -m app.media_worker` loads the worker module twice, giving two copies of each error class. The worker's handlers were one copy; what the converter client raised was the other.
  - **The effect:**
    - a converter restart was charged as "an unexpected error";
    - **the disk filling mid-conversion would still have failed films after 4 attempts**, the incident's fix notwithstanding.
  - **Fixed in #45.** Without F1, Milestone 1's main protection would not have worked once deployed.
- **F2.** `ops report --json` always crashed. Fixed in #45.

## Performance

From [FFMPEG_BENCHMARKS.md](../operations/FFMPEG_BENCHMARKS.md) and production's worker log, 28–30 November.

| | Measured |
| --- | --- |
| A 45-minute episode on the server | 23 min to convert, 7.4 min to publish, about 31.5 min in all |
| Films ready a day, one worker | About 30 at most; 24 is used for planning |
| Preset | `veryfast` stays. `superfast` is a third faster but files are 32–47% larger, which costs more in R2 for ever. `faster` is 28–39% slower |
| x264 on 3 threads | 21% faster on x86; **not yet checked on the ARM server** |
| Parallel publishing (#41) | Not yet measured on the server. Publishing was 18% of the worker's time |

## Storage and cost

**Storage efficiency:**
- **Disk:** nothing outlives its film on the media volume any more.
  - Published films' files go once R2 is verified.
  - Deleted drafts are removed before new work.
  - Abandoned uploads end after the 14-day resume window, once cleanup is enabled.
- **Peak use:** bounded by admission. The 100 GiB reserve and the 3.5× conversion workspace are counted before an upload is accepted.

**Cost:** no new infrastructure is needed.
- R2 grows by about 3.6 GB per average film, $0.054 a month each: about $54 a month at 1,000 films, $540 at 10,000.
- The 500 GB media volume is likely billed at roughly $21 a month, beyond the free block storage. Check the invoice.

**When to upgrade:**
- **Media disk:** when the dashboard trend stays above 70% between bulk uploads. The cheapest next step is holding queued originals in R2 (Phase 3), about a third of block storage's price per GB.
- **CPU:** when the oldest waiting film passes 48 hours for a week. That means a second worker at roughly $55 a month, which itself needs Phase 3.

Details: [CAPACITY_AND_COST_PLANNING.md](../operations/CAPACITY_AND_COST_PLANNING.md).

## Remaining limitations

**Not built:**
1. **The queue's only copy is on an unbacked-up volume.** A volume failure would lose every film not yet published.
2. **The media volume stays the limit on the queue.** Phase 3, holding queued originals in R2, isn't planned.
3. **There is one worker.** A second needs Phase 3, so any worker can fetch originals.

**Not yet proven on production:**

4. **The recovery tests ran on a local stand-in.** Not tested:
   - real R2 and Neon;
   - the ARM server;
   - 100 real films over 24 hours;
   - the Cloudflare tunnel;
   - a truly full disk.

Outside this brief: the API and upload-proxy containers aren't locked down.

## Before production

1. **Read-only baseline and backups.** Stage A: `ops report`, the volume's free space, and a note of the queue.
2. **Neon.** A backup branch before each migration, named `before-0022` and so on.
3. **Merge the PRs in order.** Then deploy stage by stage:
   - **B:** #32, migration 0022;
   - **B2:** #33;
   - **C:** #34, migration 0029;
   - **D:** #35, migration 0030;
   - **M:** #36 and #37, migrations 0031 and 0032;
   - **S:** #43;
   - **W:** #44;
   - **R:** #45.
4. **Settings files.** `alerts.env` with SMTP details, if alerts should email rather than only log. The volume marker for the storage guard.
5. **Cleanup's first real run.**
   - **Stage E:** run the dry run and review each category.
   - **Stage F:** enable cleanup one category at a time, with your approval.
6. **Turning on protection.** At Stage I, set admission to `enforce` and turn on routine cleanup.

## Rollback

| What | How |
| --- | --- |
| **Code** | Run `deploy.sh --no-pull` on the previous commit, at any stage. The database stays as it is, since every migration only adds |
| **A migration that went wrong** | Restore its Neon backup branch. Never downgrade on Neon |
| **Cleanup** | It deletes nothing unless enabled and asked. Turn it off with `VELORAUG_MEDIA_CLEANUP_ENABLED=false` |
| **Admission** | Set `VELORAUG_MEDIA_ADMISSION_MODE=observe` or `off`. A pause is lifted from Admin → Storage |
| **Container lockdown** | Remove the lockdown lines from the three services (Stage S) |

Each stage in [PRODUCTION_ROLLOUT.md](../operations/PRODUCTION_ROLLOUT.md) has its own checks, failure handling and acceptance criteria.

## Next actions

**Decisions for you:**
1. **Approve the rollout to start:** Stage A, then B. Pick a quiet time; nothing should be converting.
2. **Check the OCI invoice** for what the 500 GB volume costs.
3. **Decide how to protect the queue:**
   - a snapshot schedule for the media volume, a paid OCI option;
   - or Phase 3, which holds queued originals in R2 and is about a third of the price per GB.

**Work to do as the rollout proceeds:**

4. After Stage B: measure the threads setting and parallel publishing on the ARM server, then decide whether to make 3 threads the default.
5. After Stage I: watch Admin → Storage for a week of bulk uploads. Then set the alert and admission thresholds from what is seen.
6. Before a second worker, or 50+ films a day: build Phase 3.
7. Outside this brief: lock down the API and upload-proxy containers the same way.

## The definition of done

The brief's section 17, with the evidence for each item.

| Requirement | Met? | Evidence |
| --- | --- | --- |
| Media processing survives individual job failures | Yes, once deployed | Leases, persisted retries, the unexpected-error path; recovery scenarios; F1 fixed |
| Disk exhaustion is prevented in advance | Yes, once admission enforces (Stage I) | `test_media_admission.py`; staging `burst_refusal` (exactly 11 of 46 admitted) and `disk_emergency` |
| Upload reservations are safe under concurrency | Yes | Advisory lock, `test_simultaneous_uploads_never_overcommit_the_disk`, 46 simultaneous uploads in staging |
| Published media can be cleaned safely | Yes | Local files go only after R2 is verified; cleanup re-checks under a row lock |
| Needed originals stay recoverable | Yes, within the decided policy | Failed films keep their source; queued films are never deleted. But the only copy is unbacked-up (limitation 1) |
| Failed and abandoned media is reconciled safely | Yes | Cleanup categories, the 14-day window, `hook_missed` and the reconcile tool |
| Cleanup is auditable and idempotent | Yes | `media_cleanup_actions`; crash-midway and duplicate-request tests |
| A missing media mount prevents unsafe writes | Yes | Volume guard and marker; `test_a_missing_media_volume_stops_everything_and_fails_nothing` |
| Existing playback still works | Yes, by test and FFmpeg decoding | Playback tests pass; published films decode fully. Players last checked by hand |
| Authentication, subscriptions and payments unchanged | Yes | No changes there; their tests all pass |
| Admins can monitor and manage storage | Yes, once deployed | Admin → Storage (#37) |
| Relevant automated tests pass | Yes | See Test results |
| Rollout and rollback are documented | Yes | PRODUCTION_ROLLOUT.md, the runbook, TRANSCODING_RECOVERY.md, MEDIA_BACKUP_AND_RECOVERY.md |

Three items hold only "once deployed", and admission only once it enforces. That is why the readiness is READY WITH CONDITIONS, not READY.
