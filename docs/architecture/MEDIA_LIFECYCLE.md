# Media lifecycle

How an uploaded film or episode moves from upload to playback, and what the media worker does when something goes wrong. Code: `services/api/app/media_worker.py`, `media_publisher.py`, `media_converter.py`, `media_ops.py`. Schema: migrations `0003`, `0015` and `0022`.

## States

The states are the same as before migration 0022. No state was added or renamed, so the admin Drafts tab, the hooks and playback keep working unchanged. The brief's longer lifecycle maps onto them like this:

| Brief's state | `media_originals.state` | Plus |
| --- | --- | --- |
| UPLOADING | `uploading` | |
| UPLOADED, QUEUED | `received` | `next_attempt_at` unset or past |
| RETRY SCHEDULED | `received`, `publishing` or `removing` | `next_attempt_at` in the future, `attempts` > 0 |
| INSUFFICIENT STORAGE | `received` | `failure_code = insufficient_storage`, `attempts` unchanged |
| VALIDATING | `checking` | under a lease |
| TRANSCODING | `converting` | under a lease, `progress` 0–99 |
| PUBLISHING, VERIFYING | `publishing` | under a lease. Local playlists are checked, every object is uploaded with its SHA-256, then verified in R2 (see "Publish verification") |
| PUBLISHED | `ready` | `ready_at` |
| CLEANED | `ready` | `local_cleaned_at` set |
| CLEANUP PENDING | `ready` | `local_cleaned_at` unset: a crash came between the commit and the deletion |
| INVALID MEDIA | `refused` | source deleted. Only on FFprobe's verdict |
| PERMANENTLY FAILED | `failed` | `failure_code`, `reason`. Source kept |
| Deleted by an admin | `removing` → `removed` | R2 objects and local files deleted first |

```text
uploading ──post-finish──▶ received ──claim (fits disk, due)──▶ checking ──▶ converting ──▶ publishing ──▶ ready
                              ▲  ▲                               │  refused (FFprobe verdict)   │
                              │  └── converter away / I/O error ─┤  (attempts + 1, backoff)      │ R2 error: attempts + 1, backoff
                              └───── out of disk space ──────────┘  (no count, storage_retry)    │ publish_attempts reached ▶ failed
                                                                    failed (output limit, timeout, FFmpeg, attempts reached)
```

## Failure codes

What to do about each one: [TRANSCODING_RECOVERY.md](../operations/TRANSCODING_RECOVERY.md).

`failure_code` is a stable name for alerts and the dashboard. `reason` stays the sentence the owner reads.

| Code | Meaning | What happens |
| --- | --- | --- |
| `insufficient_storage` | Under 1 GiB free during conversion, `ENOSPC`, or the original doesn't fit at claim time | Back to `received` after `storage_retry_seconds`. **Never counts as a failure, never deletes** |
| `converter_unavailable` | The converter socket is missing, refused or reset | Retry with backoff, up to `conversion_attempts`, then `failed` |
| `converter_io`, `worker_io` | A file error inside the converter or the worker, or an unexpected exception | Same as above |
| `output_limit` | Over 80 GiB of output: a broken or huge source | `failed` |
| `timeout`, `stalled` | Over 12 h, or no progress for 10 min | `failed` |
| `ffmpeg_failed` | FFmpeg failed `ATTEMPTS` (3) times | `failed` |
| `probe_timeout` | FFprobe took over 300 s | `failed`. Source **kept**; before 0022 it was refused and deleted |
| `missing_source` | The upload's file is gone, with the media folders verified | `failed` |
| `publish_failed`, `verification_failed` | An R2 upload error, or an R2 size that doesn't match | Retry with backoff, up to `publish_attempts`, then `failed`, files kept |
| `remove_failed` | An R2 or local deletion failed | Retried at most hourly, never given up, so nothing is orphaned |

Backoff is `retry_base_seconds × 2^(n−1)`, capped at `retry_max_seconds`, with ±20% jitter.

## Ownership, leases and recovery

- `claim()` and `_take()` set `lease_owner` (the worker's ID) and `lease_expires_at` inside the same `FOR UPDATE SKIP LOCKED` update. No two workers can take one original.
- A heartbeat thread renews the leases this worker holds every `lease_seconds / 3`.
- `recover()` at start-up puts back `checking` and `converting` originals whose lease has run out, has no owner (rows from before 0022), or belongs to this worker (the same container, restarted). Every `recover_seconds` the worker also puts back any expired lease, so a replaced container's work is picked up.
- A live lease of another worker is never touched.
- A converted original moves to `publishing` only while its worker still holds the lease. If the database was away for longer than `lease_seconds` and another worker put it back meanwhile, the converting worker doesn't publish it. It is converted again, and only the new lease publishes it.
- On SIGTERM (since #44) the worker hands back what it holds and stops. A conversion is stopped at its next progress line, within about a second: the worker hangs up on the converter, which kills FFmpeg; the half-made output is deleted and the original goes back to `received`. A publish stops at the next file sent and goes back to `publishing`, its files kept. Neither counts as an attempt or waits a back-off, and the lease is cleared, so the next worker takes it at once. `stop_grace_period` is 3 minutes. If the worker is killed anyway, the lease expires and the original is put back, as before.
- Draining (since #44): while `/tmp/veloraug-drain` exists, the worker finishes what it holds, takes nothing new and writes `/tmp/veloraug-drained`. `deploy.sh --media-wait` uses it. See the runbook, §10.

## Order of work

1. `storage_problem()`: if a media folder is missing, is a symbolic link, or lacks the volume marker, **do nothing** and log `worker.storage_unavailable`.
2. Recover expired leases, sweep missed `post-finish` hooks, and purge deleted editions.
3. One due `removing` original, else one due `publishing` original. These free disk. After `cleanup_per_cycle` of them in a row, one conversion goes through.
4. `claim()` the oldest due `received` original whose `size × output_ratio` fits in `free − conversion_reserve_bytes`. A larger one waits, and a smaller one may go first.

A worker does one thing at a time, so on its own a deletion waits behind a whole film's conversion, an hour or more. Production therefore also runs `media-cleanup`, the same image with `CONVERTS=false`. It does steps 1–3 with no `cleanup_per_cycle` limit, and never step 4. Both workers take work under a lease, so they never handle the same original. An original keeps its lease while publishing, so the worker that converted a film publishes it. The converting worker still cleans up between films, so deletions still happen if `media-cleanup` is down. Only the converting worker reports the capacity gauges.

## Publish verification (Milestone 2)

`Publisher.publish` marks an original `ready` only once all of these checks pass. Its local files are deleted only after that commit.

1. **Before anything is sent.** `hls_problems()` checks that:
   - the master playlist names at least one quality;
   - each quality's `index.m3u8` exists, ends with `#EXT-X-ENDLIST`, and names at least one chunk;
   - it names only plain file names (no `/`, no `..`, no URL) that exist in its own folder.

   An output folder with a symbolic link in it is refused, so a link can never upload the file it points at.
2. **Upload.** Chunks, then each quality's playlist, then the master, as before. Every object carries `x-amz-meta-sha256`.
3. **Remote check** (`verify_remote()`). A single `ListObjectsV2` of `movies/<item>/<original>/` must hold every object sent, at its local size. Then:
   - **Sent in one request** (under 64 MiB: every chunk, playlist and init file): the listed ETag must equal the local MD5. R2 computes that ETag from what it stored, so a corrupt object of the right size fails.
   - **Sent in parts** (`download.mp4` files of 64 MiB or more): a multipart ETag isn't a checksum of the content, so it is never used. Six 1 MiB ranges are read back instead, spread from the start to the end, and compared with the local file. This is a sample, not a full check. It catches truncation and misplaced or corrupt parts, but not a single changed byte between samples.
   - **An ETag that isn't 32 hex digits** is counted as "size only" and logged.
   - **Objects under the folder that weren't sent** (left from an earlier attempt) are counted and logged. They don't fail the publish.

A failed check raises `PublishError`. The worker records `failure_code = verification_failed` and retries with backoff, re-uploading everything. After `publish_attempts` tries the original is `failed`, and its files are kept. The log line `original … verified in R2: N by MD5, N by read-back, N by size only` gives the counts for each publish.

**Before deploying,** run `scripts/check_r2.py` against the production bucket. The command is in [PRODUCTION_ROLLOUT.md](../operations/PRODUCTION_ROLLOUT.md) Stage B2: the worker's image doesn't contain `scripts/`, so it is mounted in. It confirms that R2 gives an MD5 ETag for a single-request upload, keeps the SHA-256 metadata, and serves byte ranges.

## History

`media_original_events` gets a row for every state change, from a trigger, whoever made the change: hooks, worker or admin. It has no foreign key, so history survives purged rows. The media role can read it but can't write it.

## Settings

All are `VELORAUG_MEDIA_*` environment variables in `media.env`, read by `WorkerSettings`. The defaults keep today's behaviour, apart from the fixes.

| Variable | Default | Notes |
| --- | --- | --- |
| `WORKER_ID` | container host name | Lease owner. The clean-up worker adds `-cleanup`, so it never shares the converting worker's name |
| `LEASE_SECONDS` | 300 | 60–3600 |
| `CONVERSION_ATTEMPTS` | 4 | Transient failures before `failed` |
| `PUBLISH_ATTEMPTS` | 6 | Was 3, in memory |
| `UPLOAD_WORKERS` | 8 | Files sent to R2 at once while publishing, 1–32. Large files (`download.mp4`) still go one at a time, each in 4 parts. `1` sends everything one at a time, as before December 2026 |
| `RETRY_BASE_SECONDS` / `RETRY_MAX_SECONDS` | 60 / 3600 | |
| `STORAGE_RETRY_SECONDS` | 300 | Wait after running out of disk |
| `OUTPUT_RATIO` | 3.5 | Measured 2.0–3.1× (audit §4.3) |
| `CONVERSION_RESERVE_BYTES` | 2 GiB | **Suggested in production: 21474836480 (20 GiB)** |
| `CLEANUP_PER_CYCLE` | 5 | |
| `CONVERTS` | true | `false` for the clean-up worker, set in `compose.prod.yaml` |
| `ROOT_MARKER` | unset (off) | For example `.veloraug-media-volume`. The file must exist in `/srv/uploads` and `/srv/output` |
| `VOLUME_ID` | unset | When set, the marker's text must equal it, for example the volume UUID |

## Operations tool

Run inside the worker container. Neither command deletes files.

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops report
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops report --entries
docker compose -f infra/compose.prod.yaml exec media-worker \
  python -m app.media_ops requeue-failed --reason "Media conversion exceeded its output limit."   # dry run
#   ... --apply   only with the owner's approval
```

`report` gives every local entry one of three verdicts:
- **eligible**: the database says the files have no further use, for example `ready`, `removed` or `refused` leftovers, or a stale workspace.
- **review**: an orphan, an unknown name, or a partial upload idle for 24 hours or more. The owner decides.
- **excluded**: needed, leased, may still resume, a failed source kept for requeueing, or a symbolic link.

Since Milestone 4 each entry also has a category, and `media_ops cleanup` acts on named categories. It is disabled by default and recorded in `media_cleanup_actions`. See [the runbook](../operations/MEDIA_STORAGE_RUNBOOK.md).
