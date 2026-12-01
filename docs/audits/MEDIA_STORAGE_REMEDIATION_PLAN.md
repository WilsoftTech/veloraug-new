# VeloraUG media storage remediation plan

This plan follows from [MEDIA_STORAGE_AUDIT.md](MEDIA_STORAGE_AUDIT.md). The finding IDs (A01-1 and so on) refer to that audit. Each phase is one PR, and each waits for the owner's approval before it starts, the same way as earlier work.

> **Status, 29 November 2026.** Phase 0 below was written for the boot-disk layout of 28 November. Since then, media has moved to the 500 GB volume at `/mnt` (audit §14), so its disk figures are out of date. Its state-guarded steps still apply, with the IDs re-checked first.
>
> **Milestone 1** is implemented on branch `feat/media-lifecycle`. It is not deployed. It covers Phase 1 items 1, 2 and 5 and Phase 5 item 1 (leases and attempts), and fixes the new findings A10-1, A10-2, A10-3, A10-5 and A10-6. It also adds the read-only cleanup dry run, `app.media_ops report`, and the requeue tool. See [MEDIA_LIFECYCLE.md](../architecture/MEDIA_LIFECYCLE.md).
>
> **Milestone 2** is on branch `feat/media-lifecycle-m2`, stacked on Milestone 1, and not deployed. It does Phase 1 item 3 and fixes A02-3: local playlist checks, an MD5 ETag check for objects sent in one request, read-back ranges for multipart objects, a listing comparison, and SHA-256 metadata.
>
> **Milestone 3** is on branch `feat/media-lifecycle-m3`, stacked on Milestone 2, and not deployed. It does Phase 3 and fixes A04-1 and A04-3: disk-aware upload admission in `pre-create`, under an advisory lock, from a worker-written capacity snapshot, with a manual pause. The browser queue now holds new uploads while the server is full. See [STORAGE_ARCHITECTURE.md](../architecture/STORAGE_ARCHITECTURE.md).
>
> **Milestone 4** is on branch `feat/media-lifecycle-m4`, stacked on Milestone 3, and not deployed. It does Phase 4 and fixes A05-1 and A06-1. Its cleanup:
> - classifies every local file by category;
> - dry-runs by default, and is disabled unless `VELORAUG_MEDIA_CLEANUP_ENABLED=true`;
> - acts only on the categories named, re-checking each entry under a row lock;
> - records every action in `media_cleanup_actions`;
> - quarantines orphans for 72 hours;
> - ends uploads only past the 14-day resume window;
> - can discard failed originals.
>
> Procedure: [MEDIA_STORAGE_RUNBOOK.md](../operations/MEDIA_STORAGE_RUNBOOK.md).
>
> **Milestone 5** is on branch `feat/media-lifecycle-m5`, stacked on Milestone 4, and not deployed. It does Phase 6 and fixes A08-1:
> - the worker checks 13 storage and transcoding rules every minute and emails the owner over SMTP, starting, reminding every 6 hours and clearing, with state kept in `media_alerts` (migration 0025);
> - a `media-watchdog` container emails if the worker goes silent;
> - the same rules are added to the Loki rule file.
>
> **Milestone 6** is on branch `feat/media-lifecycle-m6`, stacked on Milestone 5, and not deployed. It does Phase 7 and fixes A09-1. It adds an Admin → Storage tab, backed by `/api/v1/admin/media/*` (migration 0026), that shows the disk, a 7-day trend, the queue, alerts, the videos and the cleanup dry run. Admins can pause and resume uploads, retry and discard videos, and request a cleanup of eligible categories, which the worker carries out only when enabled. See runbook §8.
>
> The brief's later phases are on stacked branches too, none deployed:
> - the FFmpeg benchmarks, brief Phase 7: [FFMPEG_BENCHMARKS.md](../operations/FFMPEG_BENCHMARKS.md), #42;
> - the security review and test coverage, brief Phases 10 and 11: [MEDIA_SECURITY_REVIEW.md](MEDIA_SECURITY_REVIEW.md) and [MEDIA_TEST_COVERAGE.md](MEDIA_TEST_COVERAGE.md), #43;
> - safer deploys, Phase 1 item 6: the worker hands back what it holds on SIGTERM, and `deploy.sh` checks media work before restarting, with `--media-wait` and `--media-now`. Runbook §10, rollout Stage W, #44;
> - Phase 8, recovery and load tests, on a free local stand-in for production: 16 scenarios pass. It found two bugs, both fixed: the worker never caught the converter's errors by type (F1), and `ops report --json` crashed (F2). [STAGING_RECOVERY_TESTS.md](../operations/STAGING_RECOVERY_TESTS.md), #45.
>
> **The final readiness report, READY WITH CONDITIONS:** [MEDIA_READINESS_REPORT.md](MEDIA_READINESS_REPORT.md).
>
> Still open:
> - Phase 2: not planned, by the owner's decision of 29 November 2026.
> - Phase 8's parts a local stand-in can't do: real R2 and Neon, the ARM server, 100 real films and 24 hours. Listed in STAGING_RECOVERY_TESTS.md.
>
> How to deploy Milestones 1–6, stage by stage, is in [PRODUCTION_ROLLOUT.md](../operations/PRODUCTION_ROLLOUT.md). Costs and limits are in [CAPACITY_AND_COST_PLANNING.md](../operations/CAPACITY_AND_COST_PLANNING.md). Recovering failed conversions is in [TRANSCODING_RECOVERY.md](../operations/TRANSCODING_RECOVERY.md), and backups and restores in [MEDIA_BACKUP_AND_RECOVERY.md](../operations/MEDIA_BACKUP_AND_RECOVERY.md).

The phases are ordered by what they do:

1. Recover disk safely.
2. Stop the disk from filling again.
3. Remove the disk as the limit on the queue.
4. Recover failed and abandoned work.
5. Speed up the worker.
6. Watch it.
7. Show it to admins.
8. Prove it.

Throughout, the "server" is the production Oracle server. Commands run as `ubuntu`, from `/opt/veloraug/repo`, unless a step says otherwise.

---

## Phase 0: Emergency storage stabilisation

**Objectives**
- Keep the disk from filling while the code fixes are written.
- Recover about 30 GB through the application's own state changes, never with a bare `rm`.

**Dependencies:** none.

**Affected components:** the admin browser upload queues, `media-worker` (one-off scripts run inside it), and Docker on the host.

**Code changes:** none.

### 0.1 Pause uploads. Owner action, no command

Every admin with the Uploads screen open should press **Pause** on every task, or close the tab. While upload ingress is broken (A05-3), each new film creates a draft, uses up an upload key and leaves a 0-byte upload. If ingress starts working before Phase 3 is deployed, about 93 GB would arrive on a disk with about 25 GB free.

**Do not fix or redeploy the upload path until 0.3 and 0.4 have run and Phase 3 is ready.**

Option B, with explicit approval: stop only the ingress proxy. Existing uploads would show "offline" and retry. Drafts would still be created in the browser, so this is a second line of defence, not a replacement for pausing.

```bash
docker compose -f infra/compose.prod.yaml stop tusd      # approval required
docker compose -f infra/compose.prod.yaml start tusd     # undo
```

### 0.2 Read-only checks. Safe at any time

```bash
df -hT / ; df -i /
sudo ionice -c3 nice -n19 du -sh /opt/veloraug/uploads /opt/veloraug/output
docker ps --format 'table {{.Names}}\t{{.Status}}'
docker logs --since 30m veloraug-media-worker-1 2>&1 | grep -v '"event":"worker\.'
docker system df
```

The queue by state, as a read-only query inside the worker. The connection string never leaves the container.

```bash
docker exec -i veloraug-media-worker-1 python - <<'EOF'
import os, psycopg
with psycopg.connect(os.environ["VELORAUG_MEDIA_DATABASE_URL"],
                     options="-c default_transaction_read_only=on") as c:
    for r in c.execute("""select state, count(*), round(sum(size_bytes)/1e9,1) gb,
                                 min(created_at)::timestamp(0) oldest
                          from public.media_originals group by 1 order by 1"""):
        print(*r)
EOF
```

### 0.3 Run the starved publishes and removals. Approval required

This frees about 26.9 GB: 3.55 GB of sources and 8.49 GB of output from 3 originals in `publishing`, and 14.85 GB from 7 in `removing`.

It uses the worker's own `Publisher`, so R2, Neon and the local files change in the same order the worker would use. Each ID is acted on only if it is **still** in the state shown, and only these IDs are touched. That way the original the worker is converting right now, which will soon enter `publishing`, is never touched.

**First, confirm with the owner that the 7 `removing` drafts were deleted on purpose.** All 7 were marked between 26 Nov 17:43 and 17:46, which looks like a bulk delete.

Run it with `DRY = True` first, read the output, then set `DRY = False`.

```bash
docker exec -i veloraug-media-worker-1 python - <<'EOF'
import logging, uuid
from app.db import Database
from app.media_worker import WorkerSettings
from app.media_publisher import Publisher, R2Settings, R2Store
logging.basicConfig(level=logging.INFO)
DRY = True
TARGETS = {
  "publishing": ["7e67ed7f-5b2f-4c7b-b6c6-60095dcc42f2",
                 "cd56981b-3893-4d87-b023-0228be9d3869",
                 "ce6dc81e-eb2e-48f0-bc88-bee6bf3a2948"],
  "removing":   ["e0f4381a-7be2-4daa-a76b-4e66762c2c27",
                 "ab76b13a-2d48-417c-a905-d1ca86379251",
                 "9210c140-7c2c-4d9d-ae63-fddb42896aba",
                 "ea860b29-22b3-4ffe-82ad-008c67ae3151",
                 "c5a053a5-21fb-4bde-9191-08b5e76cf1b9",
                 "1ce6ed2b-1363-4eb7-80ce-983429fa1df5",
                 "18692e8f-bfcd-4d19-94ce-d7f99b80a132"],
}
s = WorkerSettings()
db = Database(s.database_url.get_secret_value(), max_size=1); db.open()
pub = Publisher(db, R2Store(R2Settings()), s.upload_dir, s.output_dir)
try:
    for want, ids in TARGETS.items():
        for raw in ids:
            oid = uuid.UUID(raw)
            with db.anonymous() as c:
                row = c.execute("select state from public.media_originals where id=%s", (oid,)).fetchone()
            state = row[0] if row else None
            if state != want:
                print("skip", oid, "is", state); continue
            print(("DRY " if DRY else "") + ("publish" if want == "publishing" else "remove"), oid)
            if DRY: continue
            pub.publish(oid) if want == "publishing" else pub.remove(oid)
    if not DRY:
        with db.anonymous() as c:
            print("purged editions:", c.execute("select public.purge_deleted_editions()").fetchone()[0])
finally:
    db.close()
EOF
```

**Verify:**
- Re-run the 0.2 queue query. The 3 originals should be `ready` and the 7 `removed`.
- `ls /opt/veloraug/output` should no longer list the 3 IDs.
- The 3 films should play in the app.

**Rollback:**
- A publish that fails leaves the original in `publishing` with its files in place, so you can run it again.
- A removal can't be undone. It's limited to drafts the owner has already deleted.

### 0.4 Prune Docker. Approval required

This is confirmed reclaimable: 1.45 GB of non-media files.

```bash
docker builder prune -f --filter until=72h
docker image prune -f            # dangling images only; in-use images are kept
docker system df                 # verify
```

**Rollback:** the next `deploy.sh` rebuilds anything it needs.

### 0.5 End uploads idle for more than 72 hours. Owner confirmation required

This frees 2.80 GB. Ask the owner first whether any admin still means to resume these 4 uploads:

| Upload | Uploaded |
| --- | --- |
| `b3ccd550` | 1.09 of 1.33 GB |
| `72267e6c` | 0.45 of 1.24 GB |
| `e83f4c00` | 0.06 of 1.36 GB |
| `6ca251f6` | 1.20 of 1.48 GB |

The script marks each one `removed` first, as `pre-terminate` would, so nothing picks it up halfway through, and only then deletes its files. Run it with `DRY = True` first.

```bash
docker exec -i veloraug-media-worker-1 python - <<'EOF'
import os, time, uuid, psycopg
from pathlib import Path
DRY = True
IDS = ["b3ccd550-21d3-48af-883d-0a6ac74c24d2", "72267e6c-4cb8-48d3-b4dc-4ad07fe6ed91",
       "e83f4c00-a560-4dc2-9b2c-404e33a9655e", "6ca251f6-ff32-4807-a3f3-a172795cd5ad"]
up = Path("/srv/uploads")
with psycopg.connect(os.environ["VELORAUG_MEDIA_DATABASE_URL"], autocommit=True) as c:
    for raw in IDS:
        f = up / raw
        idle_h = (time.time() - f.stat().st_mtime) / 3600 if f.exists() else None
        if idle_h is None or idle_h < 72:
            print("skip", raw, "idle", idle_h); continue
        if DRY:
            print("DRY remove", raw, f"{f.stat().st_size/1e9:.2f} GB idle {idle_h:.0f} h"); continue
        n = c.execute("""update public.media_originals set state='removed',
                         reason='Removed after 72 hours without progress.', updated_at=now()
                         where id=%s and state='uploading'""", (uuid.UUID(raw),)).rowcount
        if n:
            f.unlink(missing_ok=True); (up / f"{raw}.info").unlink(missing_ok=True)
        print("removed" if n else "skip (state changed)", raw)
EOF
```

### 0.6 Hold bulk uploads

Keep bulk uploads paused until free space is at least 60 GB **and** Phase 3 is deployed. The queue drains at about 1.3 GB/h, about 30 films a day, so the 0.3 recovery plus about 2 days of draining gets there.

**Acceptance criteria for Phase 0:**
- Free space is at least 50 GB.
- No `publishing` or `removing` original is older than 1 hour, except one the worker is actively handling.
- No new 0-byte uploads are being created.

**Deployment risk:** low. No code changes, and every step is guarded by state.

---

## Phase 1: Safe media lifecycle and cleanup

**Objectives**
- Work that frees disk always runs first.
- Local files can never outlive their original.

**Dependencies:** Phase 0.

**Affected components:** `services/api/app/media_worker.py`, `media_publisher.py`, and a new migration.

**Proposed implementation**

1. **Change the order in `run_once`** (A02-2). The new order:
   1. A due `removing` original.
   2. A due `publishing` original.
   3. Only then, `claim()`.

   Add a configurable cap, `VELORAUG_MEDIA_MAX_CLEANUP_PER_CYCLE`, so a large deletion can't stall conversion indefinitely.
2. **Keep attempts in the database.** Add `publish_attempts`, `next_attempt_at` and `last_error` to `media_originals`, in place of the in-memory `self.retries`. Back off exponentially: `RETRY_SECONDS × 2^n`, capped at 1 hour. After N attempts the original moves to `failed` with its reason.
3. **Stronger verification** (A02-3):
   - Send `ChecksumSHA256` with each object, so R2 checks the content.
   - Before committing, list `movies/<item>/<id>/` and compare it with the local file set. Every segment named in each `index.m3u8` must be present.
4. **A reconciler** (A02-4), run every 15 minutes by the worker:
   - Local `uploads/<id>` or `output/<id>` whose original is `ready`, `removed` or missing: delete it and log it as an audit event.
   - `output/<id>` whose original is `received`, `checking` or `converting` but isn't being worked on: delete it, since conversion always restarts.
   - Every deletion is limited to `<dir>/<uuid>` for real UUIDs, never a path from user input.
   - It has a `--dry-run` mode and logs every action.
5. **Check deletions.** Replace `rmtree(..., ignore_errors=True)` with logging of every failure, so the reconciler catches whatever is left.
6. **Make deploys safer.** On `SIGTERM`, finish the current publish or roll it back, and say so in the log. `deploy.sh` should warn when `converting` or `publishing` is active. *Done in #44:* a publish is rolled back (handed back as `publishing`, nothing committed) rather than finished, since one takes about 7 minutes; `deploy.sh` stops rather than only warning, unless given `--media-wait` or `--media-now`.

**Database migration:** yes. Add 3 columns, defaulted and nullable, so the migration is backwards-compatible.

**Configuration:**
- `VELORAUG_MEDIA_MAX_CLEANUP_PER_CYCLE` (default 5)
- `VELORAUG_MEDIA_PUBLISH_ATTEMPTS` (default 5)
- `VELORAUG_MEDIA_RECONCILE_SECONDS` (default 900)

**Tests:**
- Unit tests for the ordering: with a `received` backlog, publishing is handled first.
- Back-off persists across a restart.
- A tampered object fails verification.
- The reconciler, including dry run, path containment, and a crash between commit and delete.

**Acceptance criteria:**
- With 100 originals `received`, a `removing` original is gone within one cycle.
- Killing the worker mid-publish never leaves files that outlive their original.

**Deployment risk:** medium. This changes the worker's main loop.

**Rollback:** redeploy the previous image. The new columns are ignored by the old code.

---

## Phase 2: Remote source storage and queue architecture

**Objectives**
- The VPS holds only in-flight work.
- Queued sources wait in R2.

**Dependencies:** Phase 1.

**Affected components:** `tusd-storage`, `media-hooks`, `media-worker`, a new R2 bucket, and `compose.prod.yaml`.

**Options compared**

| | A: tusd `s3store` straight to R2 | B: post-finish transfer by the worker ("stager") | C: grow the boot volume |
| --- | --- | --- | --- |
| Local disk for uploads | about 0. tusd buffers at most a few parts in its temp folder | The whole upload, until it's transferred | All of it |
| Reliability | tusd's own resumable multipart. Hooks are unchanged | A second copy step, retryable, with the source deleted only after a verified `HEAD` and checksum | Unchanged |
| Complexity | Low–medium: tusd flags, credentials, and an R2 lifecycle rule for incomplete multipart uploads | Medium: new state `staging` and transfer code | Lowest |
| Cost | About $0.015 per GB-month only while waiting, plus Class A ops per part. Under $10 a month for a 500-film queue (unverified) | Same, plus local disk during upload | Paid: the server is on Always Free (confirmed), and its 193 GiB volume is already at the roughly 200 GB free block storage cap |
| Risk | R2's S3 compatibility with tusd s3store must be tested: multipart, `.info` objects, part size of at least 5 MiB | Local disk can still fill during a burst | Only postpones the problem |

**Recommendation: Option A.** Keep Option B as the fallback if R2 doesn't pass a staging test with tusd `s3store`.

**Proposed implementation (A)**

1. Create a new private bucket, `veloraug-sources`, with credentials scoped to it, separate from the playback bucket.
   - Lifecycle rule: abort incomplete multipart uploads after 15 days, matching the 14-day resume token.
   - No public access.
2. In tusd, replace `-upload-dir` with:
   - `-s3-bucket=veloraug-sources`
   - `-s3-endpoint=https://<account>.r2.cloudflarestorage.com`
   - `-s3-part-size=67108864`
   - A small `-s3-transfer-acceleration`-free configuration
   - Credentials from a new `sources.env`

   `pre-create` and `post-finish` hooks are unchanged, and the upload ID still equals the original ID.
3. The worker claims an original, then downloads its source to `/srv/work/<id>/source`, a per-job workspace, with `download_file` multipart and a size check. The converter still only reads local files (`-protocol_whitelist file`), so the sandbox doesn't change.
4. After publishing, delete `sources/<id>` and the local workspace.
   - **Owner decision, 29 November 2026: delete sources at once when published.** They aren't kept in Infrequent Access.
5. `Publisher.publish` no longer needs the source (`media_publisher.py:292`). Change it to check the R2 source object instead.
6. Migrate in two steps:
   - Run both stores while the local queue drains. The worker reads the source from local disk if it's there, otherwise from R2.
   - Then remove the `/opt/veloraug/uploads` mount.

**Database migration:** optional. A `source_store` column (`local` or `r2`) makes the transition easier.

**Configuration:** a new `sources.env` and tusd S3 flags.

**Tests:**
- Staging: a 3 GB upload with forced disconnects resumes. Hooks fire.
- A kill at every stage (upload, download, convert, publish) recovers.
- The lifecycle rule really aborts orphaned multipart uploads.

**Acceptance criteria:**
- `/opt/veloraug/uploads` stays under 1 GB during a 100-film bulk upload.
- Local disk use is bounded by the per-job workspace.

**Deployment risk:** medium–high, because the upload path changes.

**Rollback:** set tusd back to `-upload-dir`. Uploads still in progress in R2 must restart. Sources already in R2 stay readable to the worker.

---

## Phase 3: Disk-aware upload admission and reservation

**Objectives**
- Uploads are accepted only when they fit.
- Several uploads can't together run the disk out of space.

**Dependencies:** Phase 1. Must be deployed **before** the upload path (A05-3) is fixed in production.

**Affected components:** `media_hooks.py`, the worker (which publishes a disk snapshot), `app_settings` and its migration.

**Proposed implementation**

1. Every 30 s the worker writes a `media_capacity` row:
   - `free_bytes`, `total_bytes` and `free_inodes` of the upload and output filesystems
   - `active_workspace_bytes`
   - `measured_output_ratio`: a rolling p90 of output ÷ source
   - `sampled_at`

   The hooks container has no disk mount and doesn't need one.
2. **Reservation model.** In `pre_create`, inside a transaction holding `pg_advisory_xact_lock(<media admission key>)`, which makes it race-safe:

   ```text
   reserved   = Σ size_bytes of 'uploading' rows still active (seen within resume window)
              − Σ bytes already received for them                 (local store only)
   queued_ws  = Σ size_bytes × ratio of 'received' rows            (local store only)
   needed     = size + (worker_concurrency × max_source × (1+ratio))
   admit if   free − os_reserve − reserved − queued_ws ≥ needed
   ```

   After Phase 2, the local terms shrink to the workspace only. An R2 budget (`max_queued_source_bytes`) takes their place.
3. **Thresholds.** These are settings in `app_settings`, editable by admins and audit-logged. The defaults below are starting points, to be tuned with Phase 8 measurements.

   | Level | Default trigger | Effect |
   | --- | --- | --- |
   | Normal | free ≥ 30% | admit |
   | Warning | < 30% | admit, then alert |
   | Restricted | < 20% or projected exhaustion < 24 h | admit only uploads that fit the reservation and are ≤ the p90 size. Alert |
   | Critical | < 10% | refuse new uploads with 507 "VeloraUG's storage is full; try again later". Uploads already in progress continue |
   | Emergency | < `os_reserve`, default 10 GB | the worker stops claiming new conversions and continues publishing and cleanup only |
   | Inodes | < 5% free | treated as Critical |

4. **Limits:**
   - A maximum individual upload size, as a setting. Suggested default 8 GB, which is twice the largest film seen. This replaces the 50 GiB maximum as the effective limit. Keep tusd `-max-size` as an outer bound.
   - A maximum number of concurrent uploads, server-side, overall and per key owner.
   - A manual **pause admission** switch.
5. If `media_capacity` is stale (worker down for more than 5 minutes), refuse with 503 instead of guessing.
6. Every refusal carries a stable `reason` code for the client and audit log.

**Database migration:** yes. Add the `media_capacity` table and new `app_settings` keys. The media role reads and writes `media_capacity`, and the API role only reads it.

**Tests:**
- 20 parallel `pre_create` calls whose sizes total twice the headroom: exactly the ones that fit are accepted.
- A stale snapshot is refused.
- An upload in progress continues when the level reaches Critical.
- Each threshold changes behaviour as described.

**Acceptance criteria:**
- The load test in Phase 8 never brings free space below `os_reserve`.

**Deployment risk:** medium. A wrong setting could refuse every upload. Ship with Warning-only (log and alert, never refuse) for 48 hours, then enforce.

**Rollback:** a setting, `admission_enforced=false`. No redeploy is needed.

---

## Phase 4: Abandoned upload and failed-job recovery

**Objectives**
- Clean up abandoned and inconsistent uploads automatically, with a dry run first.
- Let an admin recover a failed original without a re-upload.

**Dependencies:** Phases 1 and 3.

**Affected components:** the worker reconciler, `media_hooks.py`, `admin_catalogue.py`, and the Drafts screen.

**Proposed implementation**

1. **Fix the sweep for missed hooks** (A05-2). Treat an upload as complete when `stat(file).st_size == size_bytes` and the file hasn't been written for at least `STALE_UPLOAD_SECONDS`. Under Phase 2, use the S3 `.info` and object `HEAD` instead.
2. **Expire abandoned uploads.** An `uploading` original with no new bytes for `upload_idle_expiry_hours` is ended. Default: the 14-day resume-token lifetime; the owner may choose shorter.
   - Mark it `removed` with a reason, then delete through tusd's internal DELETE (`pre-terminate` path), or delete the files.
   - Active uploads are protected by checking the file's mtime, or the object's last-modified time.
   - Dry run, audit log, idempotent. A cluster-wide advisory lock ensures only one reconciler runs at a time.
3. **Reconcile:**
   - Files without a DB row: quarantine-list them, then delete after N days.
   - Rows in `received` or `publishing` with no source: mark `failed` with "source missing".
   - A key used with no upload created: release or expire it.
4. **Failed originals** (A06-1):
   - Keep the source for `failed_retention_days`, default 7, then delete it through `removing`.
   - Add admin actions on the draft: **Retry conversion** (sets `received`, resets attempts) and **Discard** (sets `removing`). Both are authorised for the admin role and audit-logged.
5. **Burned keys and 0-byte uploads** from A05-3:
   - A one-off cleanup, run through the same dry-run tooling, once the owner confirms.
   - The browser queue should stop moving on to the next film when a PATCH fails with 401 or 411. Treat these as stop errors, not network errors.

**Database migration:** add `source_deleted_at`, plus settings keys.

**Tests:**
- An active upload is never expired.
- Dry run output matches what a real run does.
- Running twice is a no-op.
- Retry and Discard enforce authorisation and write an audit log.

**Acceptance criteria:**
- A seeded set of each inconsistency is resolved in one cycle.
- A re-run changes nothing.

**Deployment risk:** medium. Start in dry-run-only mode for one week.

**Rollback:** disable the reconciler with a setting.

---

## Phase 5: Worker optimisation and queue management

**Objectives**
- More throughput, measured.
- Safe to run more than one worker.

**Dependencies:** Phase 1. Phase 2 is needed for a remote worker.

**Affected components:** `media_worker.py`, a migration, and compose.

**Proposed implementation**

1. **Leases** (A06-2):
   - Add `locked_by`, `lease_expires_at` and `heartbeat_at`. The heartbeat runs every 30 s while converting or publishing.
   - `recover()` only resets originals whose lease has expired, never all of them.
   - Add an `attempts` column and a terminal `failed` state after N attempts. This is the dead letter.
2. **Pipeline publishing.** Publish in a second thread while the next original converts. Keep at most 1 publish in flight, so peak workspace is no more than 2 jobs. With remote sources, that's about 16–30 GB at p90 or worst case.
3. **An encoding A/B test.** Compare `veryfast` with `superfast` on 10 VJ files. Measure SSIM, VMAF and size. Adopt only if the quality loss is within a threshold the owner agrees.
4. **Priority.** An optional `priority` column, set by an admin ("convert next").
5. **Scale out.** Leases make a second worker safe, on a separate ARM host with Phase 2 remote sources. Decide on cost after Phase 8 measurements. The server is on OCI Always Free (confirmed), and its 4 OCPU / 24 GB use the whole free A1 allowance, so any second worker is paid.
6. **Do not raise concurrency on this host.** The CPU is already the limit: x264 uses all 3 assigned cores.

**Database migration:** yes. Add lease and attempt columns.

**Tests:**
- Two workers never process the same original.
- A killed worker's lease is recovered after it expires.
- Pipelining keeps peak disk within 2 workspaces.

**Acceptance criteria:**
- Completions per hour improve by at least 10% from pipelining on the same host.
- No duplicate processing in a 2-worker test.

**Deployment risk:** medium.

**Rollback:** previous image. A single worker with leases behaves as it does today.

---

## Phase 6: Storage monitoring and alerting

**Objectives**
- Find out before the disk does.
- Every alert says what to do.

**Dependencies:** Phases 1 and 3, which provide `media_capacity` and correct gauges.

**Affected components:** the worker, a notifier, and OCI Monitoring or another channel.

**Proposed implementation**

1. **Correct gauges** (A07-2), each in its own field:
   - oldest `received` by `created_at`
   - oldest `publishing` and oldest `removing`
   - counts by state
   - completions per hour
   - free bytes, inodes, consumption rate (10-minute slope) and projected time to full
   - reserved bytes
   - workspace bytes
   - R2 errors per hour
   - reconciler results
2. **Alerting without new servers.** The worker evaluates the rules and sends deduplicated notifications to an owner-chosen channel: email, Telegram bot or webhook, still to be decided.
   - One message per condition. It is repeated every 6 hours while the condition lasts, and a "resolved" message follows.
   - Each alert carries context, for example: "Disk 82%, falling 1.2 GB/h, full in about 19 h. Queue 140 received / oldest 52 h. 3 publishing waiting. Suggested action: …".
3. **External heartbeat.** A dead worker can't alert, so a free external dead-man check, such as a Healthchecks-style ping, catches it. Alternatively use OCI Monitoring with an alarm on the OCI agent's filesystem metric, which costs nothing extra on OCI's free tier. Unverified.
4. Add `sar -F` (`SADC_OPTIONS="-S XDISK"`), so disk history survives container recreation.
5. **Optional, later:** Prometheus and node_exporter only if a Grafana host already exists. Not justified at today's scale.

**Initial thresholds**, to be tuned in Phase 8:

| Alert | Trigger |
| --- | --- |
| Disk Warning | 75% |
| Disk Critical | 85%, or time to full < 24 h |
| Queue age | oldest `received` > 24 h |
| Stuck `publishing` or `removing` | > 2 h |
| Worker heartbeat | missing for 5 min |
| R2 failures | > 5 in 1 h |
| Reconciler | any error |

**Database migration:** none beyond Phase 3.

**Tests:**
- A simulated disk fill fires Warning, then Critical, then Resolved, exactly once each.
- A stopped worker triggers the external check.

**Acceptance criteria:**
- Every alert in the table can be triggered in staging and carries its context.

**Deployment risk:** low.

**Rollback:** disable the notifier.

---

## Phase 7: Admin Storage & Media Operations dashboard

**Objectives**
- Admins see storage and queue health.
- Admins can act safely.

**Dependencies:** Phases 3, 4 and 6, which provide the data and actions.

**Affected components:**
- A new `GET /api/v1/admin/media/status`, which reads `media_capacity` and aggregates `media_originals`.
- Action endpoints.
- A new tab in `apps/client/lib/admin/admin_screen.dart`, beside Drafts, Library, VJs, Payments and Settings.

The tab reuses the existing design system and the `revenue_chart.dart` chart patterns.

**Access**
- Read: any admin.
- Actions: an owner-level admin.
- Every action goes through `audit.event` and needs a confirmation dialog that names the effect, for example "Delete 4 uploads (2.8 GB). This cannot be undone."
- No paths, signed URLs, bucket names or credentials are ever returned. Only IDs, titles, sizes and states.

**Wireframe (desktop; on mobile the sections stack in the same order)**

```text
┌ Storage & media ───────────────────────────────────── Updated 12 s ago ┐
│ [Admission: ● Normal]  [Pause uploads]                                 │
├────────────── Server disk ───────────┬────────── Processing ───────────┤
│ ███████████████░░░  82% of 193 GB    │ Uploading   6   (8.1 GB left)   │
│ Free 35 GB · Reserved 9 GB           │ Waiting    41   oldest 19 h     │
│ Falling 1.1 GB/h · Full in ~31 h     │ Converting  1   ▓▓▓▓░ 64%       │
│ [7-day trend sparkline]              │ Publishing  1   ▓▓░░░ 38%       │
│                                      │ Failed      2   [Review]        │
│ R2 library ≈ 0.45 TB                 │ Ready today 27 · ~1.3 / hour    │
│                                      │ Queue clears in ~32 h           │
├────────────── Breakdown ─────────────┴─────────────────────────────────┤
│ Waiting sources   38.0 GB  ████████████                                │
│ Incomplete uploads 8.1 GB  ███                                         │
│ Converting work    2.7 GB  █                                           │
│ Failed, kept       3.1 GB  █   [Retry] [Discard]                       │
│ Reclaimable        2.8 GB  █   [Preview cleanup]                       │
├────────────── Jobs ────────────────────────────────────────────────────┤
│ Title · VJ · state · size · waited · progress · error (expandable)     │
├────────────── Limits (owner) ──────────────────────────────────────────┤
│ Warning 30% · Restricted 20% · Critical 10% · OS reserve 10 GB         │
│ Max upload 8 GB · Concurrent uploads 2 · Idle expiry 14 d   [Edit]     │
└────────────────────────────────────────────────────────────────────────┘
```

**Components**
- `StorageGauge` (bar, free, reserved, rate, time to full)
- `AdmissionBadge` (5 levels, with the reason)
- `QueueSummary`
- `BreakdownBars`
- `JobTable`, paged and filterable by state, with error detail
- `CleanupPreview`: a dialog listing the candidates from a dry run, with the total, and a typed confirmation
- `LimitsForm`: validated, and shows the effect

Data refreshes every 15 s while the tab is visible.

**Actions:** pause or resume admission, retry or discard a failed original, preview and run cleanup, and edit thresholds and limits. All of them are server-checked, idempotent and audit-logged.

**Database migration:** none beyond earlier phases.

**Tests:**
- Widget tests at 2× text scale, as for existing admin screens.
- Authorisation tests for every action.
- No sensitive field in the API response (schema test).

**Acceptance criteria:**
- The dashboard numbers match `df` and SQL within one refresh.
- A non-owner can't run any action.

**Deployment risk:** low. Read-mostly.

**Rollback:** hide the tab.

---

## Phase 8: Load testing, recovery testing and production validation

**Objectives**
- Prove that Phases 1–7 hold under bulk load and failure.
- Set the thresholds from measurements.

**Dependencies:** all earlier phases, in staging, with a separate bucket and Neon branch.

**Tests**
1. **Bulk upload:** 100 films with real VJ files across 4 concurrent browsers and 2 admins. Admission must keep free space above `os_reserve`, and no upload may be cut off in progress.
2. **Burst refusal:** sizes totalling 3× the headroom. Exact admission, clear messages.
3. **Kill tests:** stop tusd, the worker, the converter, the host (reboot), cloudflared and Neon (network block) at each stage: upload, download, convert, publish, commit, cleanup. No loss, no duplicates, no leaked files after the reconciler runs.
4. **R2 failure:** inject 5xx responses and timeouts. Back-off, then `failed`. No partial `ready`.
5. **Disk exhaustion:** fill to the Emergency level. The worker stops claiming. Publish and cleanup continue. Alerts fire.
6. **Throughput:** 24 hours sustained. Record completions per hour, CPU and workspace peaks, and update the capacity model in the audit (§9).
7. **Playback regression:** films and series episodes converted before and after the change play on web and Android. Downloads play. Subscriptions and passes are unaffected.

**Acceptance criteria:** every test passes, and the measured thresholds are recorded in settings and the runbook.

**Deployment risk:** none to production. Run it in staging.

**Rollback:** n/a.

---

## Decisions needed from the owner

1. Approve Phase 0.3, 0.4 and 0.5. Confirm that the 7 `removing` drafts were deleted on purpose, and that the 4 idle uploads can go.
2. Who pauses the admin upload queues, and when bulk uploads may resume.
3. ~~Phase 2: whether to keep sources after publishing.~~ Decided 29 Nov 2026: deleted once published. Holding queued sources in R2 until then isn't planned.
4. Default maximum upload size (suggested 8 GB) and idle expiry (suggested 14 days).
5. Alert channel: email, Telegram or webhook.
6. Whether to budget for a second worker host after Phase 8.
7. Remove the unused `*.save` and `*.bak-*` secret copies in `/opt/veloraug/env`.
