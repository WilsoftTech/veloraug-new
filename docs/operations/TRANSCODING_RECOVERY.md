# Transcoding recovery

What happens when a conversion or publish goes wrong, what the worker fixes by itself, and what an operator does when it doesn't. This covers the code from Milestone 1 onwards (PR #32 and later). Until Stage B of [the rollout](PRODUCTION_ROLLOUT.md) is deployed, production still runs the older worker: see "Before Stage B" at the end.

The design is in [MEDIA_LIFECYCLE.md](../architecture/MEDIA_LIFECYCLE.md). For storage problems (a full disk, a missing volume, cleanup), see [the runbook](MEDIA_STORAGE_RUNBOOK.md). For lost data, see [MEDIA_BACKUP_AND_RECOVERY.md](MEDIA_BACKUP_AND_RECOVERY.md).

Every command runs as `ubuntu` from `/opt/veloraug/repo`, with the runbook's alias:

```bash
alias ops='docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops'
```

## The rules recovery relies on

1. **A queued or failed film's source is never deleted by a failure.** Only three things delete a source:
   - a successful publish;
   - FFprobe refusing the file as not a film;
   - an admin's Discard or delete.
2. **Local files are deleted only after the database commit that makes them unneeded.** A crash between the two leaves files behind, never a film without files.
3. **Half-made output is always thrown away.** A conversion that is interrupted or retried starts again from the beginning. Nothing is resumed part-way.
4. **Every retry is counted and has an end.** Transient failures retry with backoff, up to `CONVERSION_ATTEMPTS` (4) or `PUBLISH_ATTEMPTS` (6). Then the film is `failed`, with its source kept. The one exception is running out of disk, which waits without counting.
5. **One film's failure doesn't stop the worker.** Each cycle's error is logged, and the next cycle carries on.

## First look

```bash
docker compose -f infra/compose.prod.yaml ps media-worker media-converter media-watchdog
ops report                     # films by state and failure code
docker compose -f infra/compose.prod.yaml logs --since 1h media-worker | grep -E 'failed|deferred|recover|storage_unavailable|verified'
```

Or open **Admin → Storage**. It lists the queue, each film's attempts and failure code, and has Retry and Discard on failed films.

## What happens, case by case

| What happened | What the worker does by itself | What you do |
| --- | --- | --- |
| **The worker was restarted or redeployed mid-conversion** | The film's lease runs out within `LEASE_SECONDS` (5 min). The restarted worker takes it back at start-up, since it has the same ID, and converts it from the beginning | Nothing. Deploy at a quiet moment so less work is lost |
| **The worker crashed, or the host rebooted** | The same. `restart: always` brings the container back, and the host's storage check stops Docker starting without the media volume | Check the volume is mounted: runbook §6 |
| **The converter restarted, ran out of memory, or its socket went away** | Code `converter_unavailable`. The film goes back to `received`, with its output deleted, and is retried after a backoff. After 4 tries it is `failed` | Find out why the converter stopped (next section). Then Retry the films that failed |
| **The disk filled during a conversion** | Code `insufficient_storage`. The film goes back to `received` without counting a try, and waits `STORAGE_RETRY_SECONDS` (5 min). Films too large for the free space wait, and smaller ones may go first | Free space: runbook §5. The films then carry on by themselves |
| **R2 was down, or refused an upload** | Code `publish_failed`. The film stays `publishing`, with its files kept, and is retried with backoff. After 6 tries it is `failed`, still with its files and source | Check R2's status page. Once it's back, Retry the failed films |
| **R2 accepted the upload, but the check found a missing, short or corrupt object** | Code `verification_failed`, handled like `publish_failed`. Every object is sent again on the next try. The film isn't marked ready | If it repeats, run `check_r2.py` (rollout Stage B2) to check R2 itself |
| **The worker stopped between publishing and deleting the local files** | The film is `ready` and plays. Its local files are left over, with `local_cleaned_at` unset | Nothing urgent. The cleanup's `published_leftover` category removes them (runbook §4) |
| **A film is stuck in `removing`** | Code `remove_failed`. Retried at most hourly, and never given up, so nothing is left behind in R2 | Look at the log for the R2 or file error. The `stuck_removing` alert fires after 2 h |
| **The database was unreachable** | The cycle fails and is retried on the next one. A lease that couldn't be renewed runs out, and the film is converted again later | Check Neon's status. Nothing to clean up |
| **A film is held by a worker that no longer exists** | Every minute, any worker puts back an expired lease. A live lease of another worker is never touched | Nothing. The `stale_leases` alert fires if it lasts |
| **The source file is gone** | Code `missing_source`, `failed`. This only happens with the media folders verified, so not because the volume is unmounted | The film must be uploaded again (see below) |
| **The media volume is missing or wrong** | The worker does nothing at all and logs `worker.storage_unavailable`. No film is failed | Runbook §6 |

Every film's state changes are kept in `media_original_events`, whoever made them. Use them to see what happened to one film, through Admin → Storage or the database.

## Failures that won't fix themselves

These codes mean trying again unchanged would most likely fail again. The source is kept, so the film can be retried after the cause is fixed, or discarded.

| Code | Meaning | Usually |
| --- | --- | --- |
| `ffmpeg_failed` | FFmpeg failed 3 times in a row | A damaged or unusual file. Look at the stderr tail in the log. Try a fresh export from the owner's copy |
| `output_limit` | Over 80 GiB of output | A broken source, or an extremely long one |
| `timeout` | Over 12 hours of conversion | A very long source, or a converter starved of CPU |
| `stalled` | No progress for 10 minutes | FFmpeg hung on a damaged part of the file |
| `probe_timeout` | FFprobe took over 300 s | A damaged file. Before Milestone 1 this deleted the source; now it's kept |
| `converter_unavailable`, `converter_io`, `worker_io` | 4 transient failures in a row | The converter is unhealthy. Fix it before retrying |
| `publish_failed`, `verification_failed` | 6 failed publishes | R2 is unhealthy or refusing the uploads |

FFprobe's verdict that a file isn't a film (`refused`) can't be retried: its source has already been deleted. Upload it again.

### Retrying and discarding

Retrying sets the film back to `received` with its tries reset to 0, and converts it from the beginning. Discarding sets it to `removing`, and the worker then deletes its source. Both work only on `failed` films, and both are recorded.

- **One film:** Admin → Storage → the film → **Retry** or **Discard**.
- **Every film with one failure code,** once the cause is fixed:

  ```bash
  ops requeue-failed --code converter_unavailable           # dry run: lists them
  ops requeue-failed --code converter_unavailable --apply   # owner approval
  ```

  Only films whose source is complete on disk are listed. The rest need a new upload.
- **Discard from the command line:** `ops discard-failed --id <id>`, then the same with `--apply`. This is **destructive**: the source is the only copy on the server.

### Uploading a film again

When a source is gone (`refused`, `missing_source`, or discarded), upload the film again from the owner's copy, with a new upload key for the same film or episode. If the film already plays, the old version keeps playing until the new one is published. The new one then takes over, and the old one is removed.

Since originals are deleted once published (owner's decision, 29 Nov 2026), this is also the only way to convert a published film again, for example for a new quality.

## When the converter keeps stopping

```bash
docker compose -f infra/compose.prod.yaml ps media-converter
docker compose -f infra/compose.prod.yaml logs --since 1h media-converter | tail -50
docker inspect --format '{{.State.OOMKilled}} {{.RestartCount}}' $(docker compose -f infra/compose.prod.yaml ps -q media-converter)
docker stats --no-stream
```

- **`OOMKilled true`:** it hit its 4 GiB limit. A conversion normally needs about 0.5 GiB, so suspect one particular source. Find the film that was converting when it stopped, in the worker's log, and discard or re-export it.
- **Restarting with an error at start-up:** usually a permission or mount problem on `/opt/veloraug/converter`. Fix it and run `docker compose -f infra/compose.prod.yaml up -d media-converter`.
- **The `converter` alert** fires when 2 films are waiting on a converter that doesn't answer.

Then retry the films that failed with `converter_unavailable`.

## Stopping and starting safely

- **To stop between films:** `docker compose -f infra/compose.prod.yaml stop media-worker`. The worker stops after its current step. Mid-conversion, Docker's kill follows the grace period. The film is then converted again from the start when the worker comes back.
- **To keep new uploads out** during maintenance: `ops admission pause --reason "…" --by <name>`. Films already queued keep converting.
- **Never delete** files in `/opt/veloraug/uploads` or `/opt/veloraug/output` by hand. Use the cleanup in runbook §4, which checks each file against the database under a lock.

## Before Stage B

The worker in production today is the one from before Milestone 1. Its three critical audit findings still apply:
- **A10-1:** a converter restart refuses the film being converted, and deletes its original.
- **A10-2:** running out of disk marks every queued film `failed`, with "Media conversion exceeded its output limit.", and nothing retries them.
- **A10-3:** a missing media volume marks every queued film `failed`, as if its file were gone.

Failed films aren't retried by anything (A06-1).

Until Stage B is deployed:
- **Keep the disk from filling:** pause bulk uploads when it is over 80%.
- **Don't restart the converter** while a film is converting. Check it's running after any restart of the host or the stack.
- **After Stage B,** put the films a full disk failed back in the queue with runbook §2.
