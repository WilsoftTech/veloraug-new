# Media lifecycle: production rollout

How to put the six media-lifecycle PRs into production, one at a time, with a way back at each step. The work itself: [the audit](../audits/MEDIA_STORAGE_AUDIT.md), [MEDIA_LIFECYCLE.md](../architecture/MEDIA_LIFECYCLE.md), [STORAGE_ARCHITECTURE.md](../architecture/STORAGE_ARCHITECTURE.md) and [the runbook](MEDIA_STORAGE_RUNBOOK.md).

**Nothing here has been run.** Each stage needs the owner's go-ahead. Destructive steps say so, and need a separate approval each time.

## The PRs and their stages

The PRs are stacked, so merge them in this order. When one is merged and its branch deleted, GitHub moves the next PR's base to `main` by itself.

| Stage | PR | What it changes | Migration | Destructive? |
| --- | --- | --- | --- | --- |
| A | none | Read-only baseline and backups | none | no |
| B | #32 Milestone 1 | Worker: leases, retries, disk-full deferral, volume guard, cleanup first | 0022 | no |
| B2 | #33 Milestone 2 | Publish verification in R2 | none | no |
| C | #34 Milestone 3 | Upload admission (observe mode), pause switch, browser holds on 507 | 0029 | no |
| D | #35 Milestone 4 | Cleanup code, **disabled** | 0030 | no |
| E | none | Cleanup dry run, reviewed by category | none | no |
| F | none | Approved cleanup, one category at a time | none | **yes** |
| M | #36 Milestone 5, #37 Milestone 6 | Email alerts, watchdog, Admin → Storage | 0031, 0032 | no |
| G, H | not planned | Originals deleted once published (owner, 29 Nov 2026); queued originals in R2 not planned | none | n/a |
| S | #43 | R2 deletion limited to one original's folder; worker, hooks and tusd containers locked down | none | no |
| W | #44 | Safer deploys: the worker hands back what it holds on stop; `deploy.sh` checks media work first, and can wait for it | none | no |
| R | #45 | Fixes found by the staging tests: converter errors caught by type (F1), `ops report --json` (F2). Also adds `infra/staging/`, which never runs on the server | none | no |
| I | none | Routine automation: enforce admission, volume marker, automatic cleanup | none | settings only |

The brief put monitoring first, as Stage A. Here monitoring is Stage M, after D, because the alerts and dashboard read tables that 0022, 0029 and 0030 create. Stage A covers the read-only part that can happen now. Stage M can follow D straight away. It doesn't wait for E or F.

## Common to every stage

### Before

1. **Check what's running:**

   ```bash
   cd /opt/veloraug/repo
   bash infra/deploy.sh --check-paid-runtime
   docker compose -f infra/compose.prod.yaml ps
   ```

2. **Pick a quiet moment.** A deploy restarts the worker, and a film being converted starts again from the beginning. With Stage B and later, the worker picks it up again once its lease has run out (at most 5 minutes). From Stage W, it hands the film back as it stops and the new worker starts it at once, and `deploy.sh` itself stops before restarting a busy worker: see [MEDIA_STORAGE_RUNBOOK.md](MEDIA_STORAGE_RUNBOOK.md) §10. Check what's in progress:

   ```bash
   docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops report | head -20
   ```

3. **Take a Neon backup branch** for every stage with a migration. In the Neon Console, go to Branches → Create branch from `main`. Name it `before-0022`, `before-0029` and so on, and check it's listed. This is the database's way back. **Never** run `alembic downgrade` on Neon.

### Running a migration

Run this on the server, over SSH, in a terminal. It uses the same throwaway container as `infra/production-migrate-0007.sh`, and changes no role passwords. Replace `0022` with the stage's revision.

```bash
cd /opt/veloraug/repo && git fetch origin main && git checkout main && git merge --ff-only origin/main
REV=0022
docker run --rm -it -e REV="$REV" \
  -v /opt/veloraug/repo:/repo:ro -v /opt/veloraug/env:/env:ro \
  python:3.13-slim-trixie bash -c '
set -euo pipefail
cp -r /repo/services/api /work && cd /work
pip install -q --disable-pip-version-check --root-user-action=ignore -r requirements-migrate.txt
export VELORAUG_NEON_AUTH_URL=$(sed -n "s/^VELORAUG_NEON_AUTH_URL=//p" /env/api.env | tail -1)
echo "Production sign-in: $VELORAUG_NEON_AUTH_URL"
read -rsp "Owner connection string of the default branch, direct (hidden): " url; echo
export VELORAUG_MIGRATION_DATABASE_URL="$url"; unset url
python -m alembic upgrade "$REV" --sql | tail -40
read -rp "Backup branch made? Type MIGRATE to apply $REV: " ok
[ "$ok" = MIGRATE ] || { echo "Stopped. Nothing changed."; exit 1; }
python -m alembic upgrade "$REV"
python -m alembic current
export VELORAUG_DATABASE_URL=$(sed -n "s/^VELORAUG_DATABASE_URL=//p" /env/api.env | tail -1)
python scripts/check_database.py
'
```

A few things to know about it:
- The migration runs in a single transaction, so a failure changes nothing.
- `--sql` prints the SQL first, for reading.
- Every migration in 0022 and 0029–0032 only adds tables, columns, functions or grants. The code from before keeps working against the new schema, and that is what makes rolling back the code safe.

### Deploying the code

```bash
bash /opt/veloraug/repo/infra/deploy.sh --migrated   # after a migration
bash /opt/veloraug/repo/infra/deploy.sh              # a stage with no migration
```

`deploy.sh` stops before restarting anything if `main` brings a migration and `--migrated` isn't given.

### Rolling back the code

```bash
cd /opt/veloraug/repo
git log --oneline -5                         # find the commit before the stage's merge
git checkout <previous commit>
bash infra/deploy.sh --no-pull               # rebuilds and restarts what's checked out
```

Leave the database as it is: the added tables and columns are ignored by the older code. To go forward again, run `deploy.sh` without options: it checks out `main` again. Restore the Neon backup branch only if the migration itself damaged data, which none of these can do, since they only add.

### Failure handling, every stage

| What happened | What to do |
| --- | --- |
| `deploy.sh` stops before the restart | Nothing has changed. Read its message |
| The API isn't healthy | Roll back the code. The API itself doesn't change in B to F |
| The worker restarts in a loop | `docker compose -f infra/compose.prod.yaml logs --since 15m media-worker`, then roll back the code |
| Films start failing | Pause uploads (`ops admission pause`, from Stage C), roll back, and requeue them later (runbook §2) |
| The migration fails | Its transaction rolls back, so nothing has changed. Don't deploy. Report the error type, never the connection string |

---

## Stage A: read-only baseline (now, no code)

**Preconditions:** none.

**Backup:** take a Neon backup branch named `before-media-lifecycle`.

**Commands**, all read-only:

```bash
df -hT / /mnt; findmnt /mnt
docker compose -f /opt/veloraug/repo/infra/compose.prod.yaml ps
cat /opt/veloraug/deployed-commit
docker exec -i veloraug-media-worker-1 python - <<'EOF'
import os, psycopg
with psycopg.connect(os.environ["VELORAUG_MEDIA_DATABASE_URL"],
                     options="-c default_transaction_read_only=on") as c:
    for r in c.execute("""select state, coalesce(reason, ''), count(*),
                                 round(sum(size_bytes)/1e9, 1)
                          from public.media_originals
                          where state not in ('ready', 'removed')
                          group by 1, 2 order by 1, 3 desc"""):
        print(*r, sep=" | ")
EOF
```

Record the output with the date. It is the "before" for the stages that follow. The line `failed | Media conversion exceeded its output limit. | N` gives the films the November incident failed (audit §14.2).

**Also do now:**
- ~~Copy the storage guard into `infra/`~~ Done: [`infra/storage/`](../../infra/storage), byte-for-byte production's (audit A10-4). Check the server still matches, read-only: `bash infra/storage/install.sh --verify`.
- Check on the OCI invoice whether the 500 GB media volume is billed (see [CAPACITY_AND_COST_PLANNING.md](CAPACITY_AND_COST_PLANNING.md)).

**Acceptance:** a dated baseline is recorded, a backup branch exists, and the host scripts are in a PR.

## Stage B: worker reliability (#32, migration 0022)

**Preconditions:** Stage A done. #32 approved and merged.

**Backup:** take Neon branch `before-0022`.

**Settings:** add to `/opt/veloraug/env/media.env`. These are suggested values; the defaults are safe without them.

```text
VELORAUG_MEDIA_CONVERSION_RESERVE_BYTES=21474836480
```

Leave `VELORAUG_MEDIA_ROOT_MARKER` unset until Stage I.

**Deploy:** run migration `0022`, then `deploy.sh --migrated`.

**Verify:**

```bash
docker compose -f infra/compose.prod.yaml logs --since 10m media-worker | grep -E "started|put back|failed|ERROR"
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops report
docker compose -f infra/compose.prod.yaml exec media-worker \
  python -m app.media_ops requeue-failed --reason "Media conversion exceeded its output limit."   # dry run
```

**Optional, needs approval:** requeue the films the incident failed. This changes states only, never files.

```bash
docker compose -f infra/compose.prod.yaml exec media-worker \
  python -m app.media_ops requeue-failed --reason "Media conversion exceeded its output limit." --apply
```

**Rollback:** the code rollback above. Columns from 0022 stay, and are ignored.

**Acceptance**, after 24 hours:
- No worker restarts (`docker compose ps` shows the same uptime).
- Films keep converting and publishing.
- `worker.queue_age` in the logs matches the oldest waiting film.
- No new `failed` with `converter_unavailable` while the converter is up.

## Stage B2: publish verification (#33, no migration)

**Preconditions:** Stage B accepted. #33 approved and merged.

Check the **production** bucket first. The dev bucket passed 9/9 on 29 Nov 2026. The check uploads two test objects under `checks/` and deletes them.

```bash
cd /opt/veloraug/repo
# The worker's image holds app/ only, so the script is mounted in. It runs
# with the worker's own settings: media.env and r2.env.
docker compose -f infra/compose.prod.yaml run --rm --no-deps \
  -v "$PWD/services/api/scripts:/srv/api/scripts:ro" \
  media-worker python scripts/check_r2.py
```

The line `PASS the listing has it, with its MD5 as ETag` must pass. If it fails, don't deploy #33.

**Deploy:** `deploy.sh`.

**Verify:** after the next publish, the worker log shows `verified in R2: N by MD5, N by read-back, 0 by size only`.

**Rollback:** the code rollback.

**Acceptance:**
- 10 publishes in a row are verified.
- No `verification_failed` codes, other than real upload errors that pass when retried.

## Stage C: upload admission, observing (#34, migration 0029)

**Preconditions:** Stage B2 accepted. #34 approved and merged.

**Backup:** take Neon branch `before-0029`.

**Deploy:** run migration `0029`, then `deploy.sh --migrated`. Leave `VELORAUG_MEDIA_ADMISSION_MODE` unset, which means `observe`. The new web app goes out with this deploy, including the queue holding uploads on 507/503.

**Verify:**

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops admission status   # a fresh snapshot
docker compose -f infra/compose.prod.yaml logs --since 1h media-hooks | grep -E "admission|refused"
```

Then pause and resume once, to see the switch work:

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops admission pause --reason "Rollout test" --by owner
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops admission resume --by owner
```

While it is paused, a test upload in the browser should say "Uploads are paused…" and wait.

**Observe for 48 hours.** Every `upload.admission_would_refuse` line should match a real shortage: compare it with `df -h /mnt` at that time. Tune `VELORAUG_MEDIA_ADMISSION_*` in `media.env` if it is too strict or too loose.

**Switch to enforcing, with approval.** Add `VELORAUG_MEDIA_ADMISSION_MODE=enforce` to `media.env`, then run `deploy.sh --no-pull`.

**Rollback:**
- Set `VELORAUG_MEDIA_ADMISSION_MODE=off` (or `observe`) and run `deploy.sh --no-pull`. This needs no code change.
- Or the code rollback.

**Acceptance:**
- 48 hours of observing with no unjustified would-refuse.
- In enforce mode, one deliberate refusal (pause), and the browser recovering by itself after resume.

## Stage D: cleanup code, disabled (#35, migration 0030)

**Preconditions:** Stage C accepted. #35 approved and merged.

**Backup:** take Neon branch `before-0030`.

**Deploy:** run migration `0030`, then `deploy.sh --migrated`. Don't set `VELORAUG_MEDIA_CLEANUP_ENABLED`.

**Verify:** the worker log says `cleanup disabled; automatic categories: none`. Then confirm that applying is refused:

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops cleanup --category refused_leftover --apply   # must refuse, exit 3
```

**Rollback:** the code rollback.

**Acceptance:**
- The refusal above.
- `cleanup-history` is empty.

## Stage E: cleanup dry run, reviewed (no code)

**Preconditions:** Stage D deployed.

**Commands**, read-only:

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops report
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops report --entries > /tmp/cleanup-review.txt
for c in published_leftover removed_leftover refused_leftover stale_workspace expired_upload abandoned_upload orphan unknown_name; do
  docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops cleanup --category $c
done
```

**Review each category with the owner, in writing.**
- For each **eligible** category, spot-check 3 entries against the database and R2. For example, a `published_leftover` film should play in the app.
- For **review** categories (`orphan`, `unknown_name`, `abandoned_upload`), decide each case. Remember the audit's 4 idle partial uploads and 49 empty uploads.

**Acceptance:** a written list of the approved categories, with sizes. `received`, `failed_source` and `active_upload` entries are never on it.

## Stage F: approved cleanup, one category at a time (**destructive**)

**Preconditions:**
- Stage E accepted.
- The owner has approved this category, for this run.
- Stage A's backup branch exists, as a database safety net. Deleted media can't be undone: R2 holds published films, but nothing holds an unpublished upload.

**Commands**, one category per run, smallest and safest first: `refused_leftover`, `removed_leftover`, `published_leftover`, `stale_workspace`.

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops cleanup --category refused_leftover   # dry run, compare with Stage E
docker compose -f infra/compose.prod.yaml exec -e VELORAUG_MEDIA_CLEANUP_ENABLED=true media-worker \
  python -m app.media_ops cleanup --category refused_leftover --apply --by owner
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops cleanup-history --limit 50
df -h /mnt
```

`orphan` and `unknown_name` are quarantined, not deleted. Delete them only later, with `quarantine_expired`, after 72 hours.

**Verify:**
- The bytes freed match the dry run.
- `ops report` no longer lists the category.
- A published film from the category still plays.

**Failure handling:** an entry that changed is `skipped`, with its reason, and a file that won't go is `failed`. Both are listed in `cleanup-history`. Stop, and read the reasons before the next category.

**Acceptance:**
- Every approved category is done.
- No playback complaints for 24 hours.
- `df` shows the space freed.

## Stage M: monitoring and the dashboard (#36, #37, migrations 0031, 0032)

**Preconditions:** Stage D deployed. #36 approved and merged, then #37.

**Backup:** take Neon branches `before-0031` and `before-0032`.

**Settings:** create `/opt/veloraug/env/alerts.env`, mode 600, as in runbook §7.

**Deploy:**
1. Run migration `0031`, then `deploy.sh --migrated`. The new `media-watchdog` container starts.
2. Run migration `0032`, then `deploy.sh --migrated`.

**Verify:**

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_alerts test-email   # the owner gets it
docker compose -f infra/compose.prod.yaml ps media-watchdog
docker compose -f infra/compose.prod.yaml stop media-worker; sleep 420; docker compose -f infra/compose.prod.yaml start media-worker
```

The stop-and-start line tests the watchdog. Do it at a quiet time: the owner should get "The media worker hasn't reported for 5 minutes", then "Cleared".

Then open **Admin → Storage** in the web app. It should match `df -h /mnt` and `ops report` within one refresh.

**Rollback:**
- Stop `media-watchdog` and remove `alerts.env`. Alerts then go to the logs only.
- Or the code rollback.

**Acceptance:**
- The test email arrives.
- The watchdog's alert and its clearance arrive.
- The dashboard numbers match the server.
- A non-admin account gets "This account isn't an admin."

## Stage S: security hardening (#43, no migration)

Can follow Stage B. It needs only the code and the compose file: [MEDIA_SECURITY_REVIEW.md](../audits/MEDIA_SECURITY_REVIEW.md), S1 and S2.

**Deploy:** the normal code deploy, at a quiet moment. It recreates `media-worker`, `media-hooks` and `tusd-storage` with their new settings:
- **The worker** restarts. A film being converted is picked up again once its lease runs out.
- **Uploads** stop for the few seconds `media-hooks` and `tusd-storage` take to restart. Browsers resume them by themselves.

**Check:**

```bash
docker compose -f infra/compose.prod.yaml ps media-worker media-hooks tusd-storage
docker inspect --format '{{.Name}} ro={{.HostConfig.ReadonlyRootfs}} caps={{.HostConfig.CapDrop}} mem={{.HostConfig.Memory}}'   $(docker compose -f infra/compose.prod.yaml ps -q media-worker media-hooks tusd-storage)
ops report
```

Then watch one film convert and publish, and one upload finish, in the logs.

**Rollback:** remove the `read_only`, `cap_drop`, `security_opt`, `mem_limit`, `pids_limit` and `tmpfs` lines from the three services and run `deploy.sh --no-pull`. The R2 check (S1) has nothing to roll back: it refuses only prefixes no caller builds.

**Acceptance:**
- All three show `ro=true caps=[ALL]`.
- A film converts, publishes and plays.
- An upload finishes.
- No `Read-only file system` or `Permission denied` in their logs for a day.

## Stage W: safer deploys (#44, no migration)

Can follow Stage B. Remediation plan Phase 1 item 6. What changes:
- **On SIGTERM**, the worker stops a conversion within seconds and hands it back as `received`, and a publish at the next file sent and hands it back as `publishing`. Nothing is counted as a failure, and the new worker takes it at once instead of waiting up to 5 minutes for the lease. `stop_grace_period: 3m` gives it time.
- **`deploy.sh`** checks, after building, whether the media worker's image changed while it holds work. If so it stops, with nothing restarted, unless given `--media-wait` (finish first, take nothing new) or `--media-now` (restart now, hand the work back). It stops the worker on its own before `up -d`, so the converter, which shares the image, never vanishes under a running worker. `--media-status` shows what the worker holds.

**This deploy itself** runs the *old* `deploy.sh` checks against the *old* worker, which has neither: deploy it when `--media-status`, or `ops report`, shows nothing converting or publishing. The new `deploy.sh` says so if asked to `--media-wait` an old worker.

**Check**, on the next deploy that changes the worker:

```bash
bash /opt/veloraug/repo/infra/deploy.sh --media-status
docker compose -f infra/compose.prod.yaml logs --since 10m media-worker | grep -E 'handed back|draining|media worker stopped'
```

**Rollback:** `deploy.sh --no-pull` on the previous commit. The old worker ignores the drain file. Nothing in the database changes.

**Acceptance:**
- A deploy while a film converts stops and explains, with nothing restarted.
- `--media-wait` finishes the film, then deploys; `--media-now` shows `handed back` and the film starts again within a poll (10 s) of the new worker starting.
- `attempts` for that film is unchanged (`ops report`, or Admin → Storage).

## Stage R: fixes from the staging tests (#45, no migration)

Can follow Stage B; best deployed with or soon after it. Found by the staging recovery tests: [STAGING_RECOVERY_TESTS.md](STAGING_RECOVERY_TESTS.md), F1 and F2.
- **F1.** The worker now catches the converter's errors by their type. Before, a converter restart read as "an unexpected error" (`worker_io`), and the disk filling mid-conversion counted towards failing the film instead of waiting for space.
- **F2.** `ops report --json` works; it always crashed before.

`infra/staging/` is for a developer's computer only. Nothing on the server uses it.

**Deploy:** the normal code deploy. It restarts the worker (Stage W: with `--media-wait` if it is busy).

**Check:**

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops report --json | head -5
```

The next time the converter restarts mid-film, the film's failure code is `converter_unavailable`, not `worker_io` (Admin → Storage, or `ops report`).

**Rollback:** `deploy.sh --no-pull` on the previous commit.

**Acceptance:** `report --json` prints JSON; no new `worker_io` codes caused by `ConverterUnavailable` in the worker log.

## Stages G and H: originals in R2 (not planned)

**Decided by the owner, 29 November 2026: originals are deleted once their film is published.** That is what the worker already does (`Publisher.publish`), so nothing changes and nothing is built for long-term originals in R2. A film converted again needs a new upload, from the owner's own copy.

Brief Phase 3 could still hold *queued* originals in R2 only until they are published, then delete them, which is still within this decision. It would end the local queue limit and the single copy on the media volume. It isn't planned. It would be a separate request: build, then G for new uploads, then H, a separately approved move of the existing backlog.

## Stage I: routine automation (settings only)

**Preconditions:** Stages C, F and M accepted. Each line below is approved on its own.

1. **Volume marker.** Create the marker files, then set the guard in `media.env`. `bash infra/storage/install.sh --uuid 5092d0f3-98e9-43a1-bb9d-5b0467399635 --marker` does the same as the commands below, and changes nothing else on a server that already matches.

   ```bash
   for d in uploads output; do
     echo 5092d0f3-98e9-43a1-bb9d-5b0467399635 | sudo tee /mnt/veloraug-media/$d/.veloraug-media-volume >/dev/null
     sudo chown 1000:1000 /mnt/veloraug-media/$d/.veloraug-media-volume
   done
   ```

   ```text
   VELORAUG_MEDIA_ROOT_MARKER=.veloraug-media-volume
   VELORAUG_MEDIA_VOLUME_ID=5092d0f3-98e9-43a1-bb9d-5b0467399635
   ```

   Run `deploy.sh --no-pull`, then check `ops report` still works. To test the guard, rename one marker for a minute: the worker should log `marker_missing` and do nothing, and the `media_volume` alert should email. Then rename it back.
2. **Admission enforced**, if it isn't already from Stage C.
3. **Routine cleanup**, only of categories already run by hand in Stage F:

   ```text
   VELORAUG_MEDIA_CLEANUP_ENABLED=true
   VELORAUG_MEDIA_CLEANUP_AUTO_CATEGORIES=refused_leftover,removed_leftover,published_leftover,stale_workspace
   ```

   With cleanup enabled, requests from **Admin → Storage** are carried out too.

**Rollback:** remove the line and run `deploy.sh --no-pull`.

**Acceptance:**
- After a week, `cleanup-history` shows only the automatic categories.
- No unexplained alerts.
- The disk trend on the dashboard is flat or falling between bulk uploads.

## Record of the rollout

Keep one line per stage: date, commit (`cat /opt/veloraug/deployed-commit`), migration, backup branch, who approved, and the result. Keep the Neon backup branches for at least 30 days after Stage I.

| Stage | Date | Commit | Migration | Backup branch | Approved by | Result |
| --- | --- | --- | --- | --- | --- | --- |
| A | 2026-12-01 | `0817fd2` (unchanged; nothing deployed) | none | `backup-before-media-lifecycle-20261201` (`br-falling-wind-b9na2kg2`, from `main`, no compute) | Owner | Done. Baseline below; storage guard matches `infra/storage/` |
| B | 2026-12-01 10:16–10:18 UTC | `16f23fe` (#32 merged) | 0022, applied as the owner role in one transaction | `before-0022` (`br-rough-waterfall-b9v4206n`) | Owner | Deployed; API healthy through the tunnel. `VELORAUG_MEDIA_CONVERSION_RESERVE_BYTES=21474836480` added to `media.env`. The new worker removed 5 of the 7 stuck drafts at once, then let one conversion through, as its cap allows. **Acceptance due 2 Dec, about 10:20 UTC** |

### Stage A baseline, 1 December 2026, 09:44 UTC

All read-only, over SSH and inside the worker with a read-only transaction.

**Disks:** boot `/` 8.2 of 193 GB used (5%). Media `/mnt` (`/dev/sdb`, ext4) 220 of 492 GB used (45%), 272 GB free.

**Services:** all up. `cloudflared` for 10 days; the rest for 45 hours, since the 28 November deploy of `0817fd2`.

**Storage guard:** `veloraug-storage-check` and `veloraug-storage.conf` match the repository byte for byte (SHA-256), and the check script is mode 755. All four `/etc/fstab` lines match. There are no volume markers yet, which is expected until Stage I.

**Queue** (`media_originals`, every state but `removed`):

| State | Originals | GB | Note |
| --- | ---: | ---: | --- |
| received | 183 | 205.2 | Oldest since 27 Nov 15:05 |
| converting | 1 | 1.0 | |
| publishing | 3 | 3.6 | Since 24 Nov: starved by conversions (audit A02-2) |
| removing | 7 | 14.8 | Since 26 Nov 17:43–17:46: starved the same way |
| uploading | 4 | 5.4 | Started 23–25 Nov; abandoned |
| refused | 1 | 0.8 | "The file's length can't be read." |
| ready | 202 | 246.2 | |

**No `failed` originals.** So the films the November incident failed (audit §14.2) have since been requeued.

**Arrivals against completions:**
- **Last 24 hours:** 63 arrived, 26 became ready.
- **Last 72 hours:** 124 arrived, 86 became ready.

The queue grows by about 37 films (about 40 GB) a day. At that rate the 272 GB free lasts about a week, and less once the worker's conversion workspace is counted. No admission control is deployed yet.
