# Media storage runbook

For whoever runs the production server. To deploy the media-lifecycle work in the first place, see [PRODUCTION_ROLLOUT.md](PRODUCTION_ROLLOUT.md). It covers checking storage, recovering failed films, pausing uploads, and cleaning up local media. Design: [STORAGE_ARCHITECTURE.md](../architecture/STORAGE_ARCHITECTURE.md) and [MEDIA_LIFECYCLE.md](../architecture/MEDIA_LIFECYCLE.md). A failed or stuck conversion: [TRANSCODING_RECOVERY.md](TRANSCODING_RECOVERY.md). Lost data and restores: [MEDIA_BACKUP_AND_RECOVERY.md](MEDIA_BACKUP_AND_RECOVERY.md).

Every command runs as `ubuntu` from `/opt/veloraug/repo`. The `media_ops` commands run inside the worker container, so credentials never leave it:

```bash
alias ops='docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops'
```

Nothing in this runbook deletes media unless the step says **destructive**. Every destructive step needs the owner's approval for that run.

## 1. Look (read-only, any time)

```bash
df -hT / /mnt
ops report                 # queue by state and failure code; local files by verdict and category
ops report --entries       # every entry
ops admission status       # upload pause, and the worker's last capacity snapshot
ops cleanup-history        # what cleanup has done
docker compose -f infra/compose.prod.yaml logs --since 30m media-worker | grep -E 'worker\.(storage|cycle|deferred)|failed'
```

What to look for:
- **`worker.storage_unavailable`:** the media volume isn't mounted, or isn't the right one. The worker does nothing until it is fixed: see section 6.
- **`worker.storage_deferred`:** an original is waiting for disk space. It isn't failed.
- **Many `failed` originals with code `converter_unavailable`:** the converter kept restarting. Check `docker compose ps` and the converter's memory use.

## 2. Recover films failed by a full disk

Before Milestone 1, a full disk marked queued films `failed` with "Media conversion exceeded its output limit.". Their sources are kept, so they can go back in the queue:

```bash
ops requeue-failed --reason "Media conversion exceeded its output limit."          # dry run: lists them
ops requeue-failed --reason "Media conversion exceeded its output limit." --apply  # owner approval
```

Only failed originals whose source file is complete on disk are listed. Others need a re-upload. Since Milestone 1, running out of disk defers a film rather than failing it, so this is a one-off.

A single failed film the owner doesn't want: `ops discard-failed --id <id>` (dry run), then add `--apply`. The worker then deletes its source.

## 3. Pause and resume new uploads

```bash
ops admission pause --reason "Storage maintenance" --by <name>
ops admission resume --by <name>
```

Uploads already started carry on. Browsers see "Uploads are paused…" and try again every 5 minutes. Upload admission is in `observe` mode until the owner switches `VELORAUG_MEDIA_ADMISSION_MODE=enforce` in `media.env`, and the pause works in either mode.

## 4. Clean up local media

The steps, in order:
1. Read the dry run.
2. Approve categories one at a time.
3. Run with cleanup enabled for that one command.

Cleanup is disabled unless `VELORAUG_MEDIA_CLEANUP_ENABLED=true`. Leave it unset in `media.env` and pass it per command, so nothing runs by itself.

| Category | Action | What it is | Safe because |
| --- | --- | --- | --- |
| `published_leftover` | delete | Local files of a `ready` original | It was verified in R2 before it became `ready` |
| `removed_leftover` | delete | Local files of a `removed` original | An admin deleted it |
| `refused_leftover` | delete | A refused upload | It can never become a film |
| `stale_workspace` | delete | Output of an original back in the queue, or failed | Conversion always starts again from empty |
| `expired_upload` | expire | `uploading`, idle past `UPLOAD_EXPIRY_HOURS` (15 days, past the 14-day resume window) | It can no longer resume. It is marked `removed` first |
| `abandoned_upload` | expire | `uploading`, idle past `REVIEW_UPLOAD_HOURS` (24 h) but still inside the resume window | **Owner decision:** the uploader could still resume it |
| `orphan`, `unknown_name` | quarantine | No database record, or a name that isn't an ID | Moved to `.quarantine/<UTC time>/`, not deleted |
| `quarantine_expired` | delete | In quarantine longer than `ORPHAN_QUARANTINE_HOURS` (72 h) | It was reviewed while in quarantine |

These are never touched: anything leased by the worker, uploads that may still resume (including any with a tusd `.lock` file), failed sources, `removing` originals, symbolic links, and anything outside its folder or on another filesystem.

```bash
ops cleanup --category published_leftover,removed_leftover,refused_leftover         # dry run
docker compose -f infra/compose.prod.yaml exec -e VELORAUG_MEDIA_CLEANUP_ENABLED=true media-worker \
  python -m app.media_ops cleanup --category published_leftover,removed_leftover,refused_leftover \
  --apply --by <name>                                                                # destructive, approved
ops cleanup-history --limit 20
ops report                                                                           # verify
```

How a run behaves:
- Each entry is checked again just before it is acted on. If anything changed, for example the worker claimed the original, it is skipped, and the history says why.
- A second run finds nothing more to do.
- If a run dies, its unfinished actions are marked `interrupted` by the next run, which then finishes the job.

**To undo a quarantine,** move the file back out of `/mnt/veloraug-media/uploads/.quarantine/<time>/`. Deleted files can't be undone: R2 holds every published film, but nothing holds an unpublished upload.

### Routine cleanup (Stage I only)

Once the categories above have each been run by hand and reviewed, the worker can do some of them by itself. Add these to `media.env` and restart the worker:

```text
VELORAUG_MEDIA_CLEANUP_ENABLED=true
VELORAUG_MEDIA_CLEANUP_AUTO_CATEGORIES=published_leftover,removed_leftover,refused_leftover,stale_workspace
```

The worker then cleans those categories every `INTERVAL_SECONDS` (900). Never add `abandoned_upload`, `orphan` or `unknown_name`: each of those needs a person to decide.

### Cleanup settings

Prefix `VELORAUG_MEDIA_CLEANUP_`:

| Variable | Default |
| --- | --- |
| `ENABLED` | `false` |
| `REVIEW_UPLOAD_HOURS` | 24 |
| `UPLOAD_EXPIRY_HOURS` | 360 |
| `ORPHAN_QUARANTINE_HOURS` | 72 |
| `FAILED_REVIEW_DAYS` | 7 |
| `AUTO_CATEGORIES` | empty |
| `INTERVAL_SECONDS` | 900 |

## 5. Disk filling fast

1. `ops admission pause --reason "Disk filling" --by <name>`.
2. Run `ops report` and see what holds the space. Usually it's `received` originals waiting to convert. They are the only copy, so **never delete them**.
3. Run the cleanup in section 4 for the safe categories.
4. Let the worker drain the queue. Removing and publishing go first, and each published film frees its source and output.
5. Resume uploads once `ops admission status` shows room.

## 6. The media volume is missing

The worker logs `worker.storage_unavailable` (`root_missing`, `marker_missing` or `volume_mismatch`) and stops claiming, publishing and removing. Nothing is marked failed. Upload admission sees no fresh snapshot and, in enforce mode, refuses new uploads.

```bash
findmnt /mnt; ls -la /mnt/veloraug-media
sudo /usr/local/sbin/veloraug-storage-check; echo $?
```

Remount the volume and restart the stack:

```bash
sudo mount -a
docker compose -f infra/compose.prod.yaml up -d
```

**Never** start containers with `/opt/veloraug/uploads` on the boot disk: tusd would write uploads there.

## 7. Storage alerts by email

The media worker checks these every minute and emails the owner. A separate `media-watchdog` container emails if the worker itself stops reporting. Each alert sends:
- one email when it starts;
- a reminder every 6 hours while it lasts;
- one email when it clears.

Alerts due at the same check share one email. Alert state is kept in `media_alerts`, so restarts don't resend.

| Alert | Fires when | Severity |
| --- | --- | --- |
| `media_volume` | The media volume is missing or isn't the expected one | critical |
| `media_disk` | The media disk is 75% used; critical at 85% | warning / critical |
| `boot_disk` | The boot disk is 85% used | critical |
| `queue_age` | The oldest film has waited 24 h to convert | warning |
| `stuck_publishing`, `stuck_removing` | An original has been publishing or removing for 2 h | warning |
| `repeated_failures` | 3 originals failed in an hour | warning |
| `converter` | 2 originals are waiting on a converter that doesn't answer | critical |
| `remote_storage` | Publishing to R2 has failed 3 times for a film | warning |
| `stale_leases` | A converting original is held by a worker that stopped | warning |
| `cleanup_failures` | A cleanup action failed in the last 24 h | warning |
| `abandoned_uploads` | An upload has been idle for over a day | warning |
| `reservations` | Uploads in progress owe more than the disk has free | critical |
| `worker_heartbeat` | The worker hasn't reported for 5 minutes (from the watchdog) | critical |

Each email says what fired, the numbers behind it, and what to do, with a pointer to this runbook. It never contains credentials, signed URLs or who uploaded what.

### Setting it up

Any SMTP mailbox works. For a Gmail account, create an app password: Google Account → Security → 2-Step Verification → App passwords. Create `/opt/veloraug/env/alerts.env` with mode 600, pasting the values on the server, never in chat:

```text
VELORAUG_ALERT_SMTP_HOST=smtp.gmail.com
VELORAUG_ALERT_SMTP_PORT=587
VELORAUG_ALERT_SMTP_USERNAME=<the sending address>
VELORAUG_ALERT_SMTP_PASSWORD=<its app password>
VELORAUG_ALERT_EMAIL_FROM=<the sending address>
VELORAUG_ALERT_EMAIL_TO=<owner address>[,<another>]
```

The connection uses STARTTLS on port 587. For TLS from the start on port 465, set `VELORAUG_ALERT_SMTP_SSL=true`.

Deploy, then send a test email:

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_alerts test-email
```

To change the thresholds, use `VELORAUG_ALERT_DISK_WARNING_PCT`, `_DISK_CRITICAL_PCT`, `_BOOT_DISK_PCT`, `_QUEUE_AGE_HOURS`, `_STUCK_HOURS`, `_FAILED_PER_HOUR`, `_HEARTBEAT_MINUTES` and `_REPEAT_HOURS`. These are starting values: tune them once real alerts have been seen.

### What it can't catch

If the whole server is down, or Neon is unreachable, nothing on it can send an email. For that, use a free external check that expects a regular ping, such as healthchecks.io, or an OCI Monitoring alarm on the instance. Neither is set up yet; the owner chooses.

The same rules also exist as Loki rules (`infra/monitoring/security-alerts.yaml`, group `veloraug-media`), ready for when a Loki ruler and Alertmanager are connected.

## 8. The admin dashboard: Admin → Storage

Every admin sees the same thing. It refreshes every 15 seconds while the tab is open.

| Section | Shows |
| --- | --- |
| Health | Whether the worker is reporting, whether uploads are open or paused (and why), and the pause/resume button |
| Media disk | Use, free space, what uploads in progress still have to send, idle uploads, and a 7-day trend from hourly samples |
| Queue | Originals by state, the oldest waiting, those waiting to try again, those ready in the last 24 h, and failure codes |
| Alerts | The alerts firing now, from section 7 |
| Videos | Each original with its title, size, length, resolution, place in the queue, progress and time left (only when the worker reported them), attempts and failure. Filters: not finished, waiting, converting, publishing, failed |
| Cleanup | The worker's dry run by category, every 10 minutes, and recent cleanup requests |

What admins can do. Each action is confirmed in the app, checked again on the server, and recorded in the audit log:
- **Pause uploads**, with a reason other admins see, and **resume** them. This is the same switch as `ops admission`.
- **Retry** a failed video: it goes back in the queue with its attempts reset.
- **Discard** a failed video, or one waiting that hasn't started: the worker deletes its upload, and the draft stays.
- **Delete selected:** asks the worker to clean the chosen *eligible* categories. It needs `DELETE` typed. The worker does it within a minute, re-checking every file, **only if `VELORAUG_MEDIA_CLEANUP_ENABLED=true` on the server**. Otherwise the request shows as Refused. Review categories (orphans, unknown files, idle uploads) can't be chosen here: use section 4.

The API never sees the media folders: everything on the dashboard comes from what the worker writes to Neon (migration 0026).

## 9. Compare the database with R2 (read-only)

`app.media_reconcile` checks every published film against the bucket itself, and accounts for everything else in it. It only lists the bucket and reads playlists: it never writes or deletes, in R2 or the database. It prints IDs, never keys or addresses.

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_reconcile             # summary
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_reconcile --entries   # every finding
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_reconcile --item <id> # one film or episode
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_reconcile --json
```

It lists the whole bucket, which takes about a minute per 50,000 objects: about 4 minutes for 150 films. Listing and reading cost R2 Class A and B operations, well inside the free allowance.

| Finding | Meaning | What to do |
| --- | --- | --- |
| `ready_missing` | **Problem.** Published, but nothing in R2 | Upload the film again ([TRANSCODING_RECOVERY.md](TRANSCODING_RECOVERY.md), "Uploading a film again") |
| `ready_broken` | **Problem.** A playlist is missing or unfinished, a file it names is missing or empty, or its qualities differ from the database | The same. The film doesn't play, or not in every quality |
| `ready_no_download` | A quality has no `download.mp4` | `python -m app.download_files --list`, then without `--list`: it makes them from the chunks |
| `ready_bytes_differ` | The bytes streamed differ from `media_renditions` | Look at the film. Playback isn't affected if it isn't also broken |
| `ready_extra` | Files under a published film that no playlist names | Left by an earlier publish attempt. Cost only |
| `not_ready` | Files of an original that isn't ready | Publishing or removing: wait. Failed: removed if the film is discarded. Removed or refused: shouldn't happen, report it |
| `unknown` | A folder under `movies/` with no such original, or under another item | Usually after a database restore. **Don't delete** until it is explained: it may be the only copy of a film |
| `legacy_original` | An original kept under `originals/`, from before 19 Nov 2026 | Deleting them is a separate owner decision |
| `other` | Outside `movies/` and `originals/` | For example `checks/`, from `check_r2.py` |

The exit status is 1 when a published film has a problem, and 0 otherwise. A film whose state changes during the run, such as one published or deleted meanwhile, is left out, and the summary says how many were.

Run it:
- after a database restore ([MEDIA_BACKUP_AND_RECOVERY.md](MEDIA_BACKUP_AND_RECOVERY.md));
- after any mistake with the bucket or its keys;
- once a month, as a routine check, and to measure what R2 holds.

## 10. Deploying while media work is in progress

From rollout Stage W. The converter and the worker share one image, so a deploy that changes the API's code restarts both. `deploy.sh` checks first, after building and before restarting anything:

```bash
bash /opt/veloraug/repo/infra/deploy.sh --media-status   # what the worker holds; changes nothing
```

It prints one line per original under a live lease, such as `converting 42%: original 4996b5af, for 12 min`, or `The media worker holds nothing.` It runs `infra/media_activity.py` inside the worker, read-only, so the connection string never leaves the container.

When the image changed and the worker holds work, `deploy.sh` stops with the images built and nothing restarted. Run it again with one of these:

| Option | What happens | When |
| --- | --- | --- |
| `--media-wait` | The worker finishes what it holds, conversion and publish, and takes nothing new. Then the deploy goes ahead. It waits up to `MEDIA_WAIT_MINUTES` (90); past that, the worker goes back to work as before and nothing restarts | The default choice. A 45-minute episode takes about 23 min to convert and 7 to publish |
| `--media-now` | The worker is stopped now. A conversion is stopped within seconds and handed back as `received`; it starts again from the beginning on the new worker. A publish stops at the next file and is handed back as `publishing`; the new worker sends its files again. Neither counts as a failed attempt | An urgent fix, or a long queue that never goes idle |

Either way, `deploy.sh` stops the worker by itself before `up -d`, with up to `stop_grace_period` (3 min) to hand back, and prints the `handed back` lines.

**How draining works.** `--media-wait` creates `/tmp/veloraug-drain` inside the worker. Between originals, the worker sees it, takes nothing new, and writes `/tmp/veloraug-drained`, which `deploy.sh` waits for. `/tmp` is in memory, so a new worker never starts drained. To drain or undo it by hand:

```bash
docker compose -f infra/compose.prod.yaml exec media-worker touch /tmp/veloraug-drain     # drain
docker compose -f infra/compose.prod.yaml exec media-worker test -f /tmp/veloraug-drained && echo idle
docker compose -f infra/compose.prod.yaml exec media-worker rm -f /tmp/veloraug-drain     # back to work
```

A worker from before Stage W ignores the file. `deploy.sh --media-wait` checks for that and says so.

**If the worker is killed instead** (more than 3 minutes to hand back, the host reboots, or out of memory), nothing is lost: its lease runs out within 5 minutes and the next worker puts the film back, as before Stage W.
