# Media storage runbook

For whoever runs the production server. It covers checking storage, recovering failed films, pausing uploads, and cleaning up local media. Design: [STORAGE_ARCHITECTURE.md](../architecture/STORAGE_ARCHITECTURE.md) and [MEDIA_LIFECYCLE.md](../architecture/MEDIA_LIFECYCLE.md).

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
