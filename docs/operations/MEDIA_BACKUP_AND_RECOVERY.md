# Media backup and recovery

What VeloraUG's media depends on, which of it has a second copy, how to get each part back, and the gaps that remain. For a conversion or publish that went wrong, rather than lost data, see [TRANSCODING_RECOVERY.md](TRANSCODING_RECOVERY.md). Costs are in [CAPACITY_AND_COST_PLANNING.md](CAPACITY_AND_COST_PLANNING.md) §7.

**Nothing here has been rehearsed.** The restore procedures below are untested until the drills at the end are done. Each restore that writes to production needs the owner's approval.

Dated 30 November 2026.

## What exists, and its copies

| What | Where | Copies | Can it be rebuilt? |
| --- | --- | --- | --- |
| **Published films:** HLS chunks, playlists, `download.mp4` | R2 bucket `veloraug`, under `movies/<item>/<original>/` | **One.** R2 stores it redundantly, but nothing protects against deletion or overwrite | Only by uploading the film again from the owner's copy |
| **Queued uploads:** originals not yet published | Media volume, `/mnt/veloraug-media/uploads` | **One**, on one block volume, with no backup | Only from the owner's copy, if it exists |
| **Published originals** | Nowhere | **None.** Deleted once published, by the owner's decision of 29 Nov 2026 | From the owner's copy |
| **Conversion output** in progress | Media volume, `/mnt/veloraug-media/output` | One | Yes: the worker converts again from the source |
| **Catalogue, users, subscriptions, payments, media state** | Neon Postgres, production branch | Neon's history, plus any backup branches | From Neon: see below |
| **Server settings and secrets** | `/opt/veloraug/env/*.env` | The owner's password manager, by the pilot plan (`docs/step-11a-pilot-deployment-plan.md`) | Yes, if the password manager copy is current |
| **Code and server set-up** | Git (GitHub), `infra/server-setup.sh`, `infra/deploy.sh` | GitHub, plus local clones | Yes |
| **Alert state, capacity history, cleanup records** | Neon | With the database | They rebuild themselves within minutes, except the history |

The film itself is the important part. The table shows its weakest moment: **between upload and publish, a film exists only on the media volume.** Once published, it exists only in R2. At no point is there a second copy that VeloraUG controls. The owner's own copy is the backup for both, and nobody has checked that it is complete (audit A02-5).

## Database: Neon

### What Neon keeps

- **Point-in-time history.** The project keeps **6 hours** of history, according to the step 6b report (`docs/step-06b-report.md`). That is short: a problem noticed the next morning is past it. Check the current window in the Neon Console, under the project's settings. A longer window may be a paid plan.
- **Backup branches.** A branch made from `main` keeps the data as it was at that moment, for as long as the branch exists. The rollout makes one before each migration, named `before-0022` and so on.

### Before risky work

Make a backup branch: Neon Console → Branches → Create branch, from `main`. Name it after the work, for example `before-cleanup-2026-12-01`, and check it's listed. Do this before:
- every migration;
- the first approved cleanup run (rollout Stage F);
- any bulk change to films or editions.

Delete old backup branches only once the work they protect has been checked. A branch costs storage only for what has changed since it was made.

### Restoring

**Never** run `alembic downgrade` on Neon, and never reset or delete the production branch.

1. **Stop what writes media state,** so the restore isn't overtaken:

   ```bash
   cd /opt/veloraug/repo
   docker compose -f infra/compose.prod.yaml stop media-worker media-watchdog
   ```

   Pause uploads too, if the API is still up: `ops admission pause --reason "Database restore" --by <name>`.
2. **Look before restoring.** In the Neon Console, make a new branch from the backup branch, or from a point in time. Connect to it read-only and check the rows that matter.
3. **Restore.** Use Neon's branch restore: it moves the production branch to the chosen point, and keeps the replaced state as a backup branch of its own. Follow Neon's current documentation for the exact steps. The connection strings don't change.
4. **Check and restart:**

   ```bash
   docker compose -f infra/compose.prod.yaml up -d
   ops report
   ```

5. **Reconcile the media:** run `python -m app.media_reconcile --entries` in the worker container ([runbook §9](MEDIA_STORAGE_RUNBOOK.md)). Its `unknown`, `ready_missing` and `ready_broken` findings are the cases in the next section.

### After a database restore

The database and the files move apart when the database goes back in time and the files don't. What `ops report` and the worker then show:

| Since the restore point, a film was | The database now says | What follows |
| --- | --- | --- |
| **published** | `received`, `converting` or `publishing`, with its source already deleted | The worker marks it `failed`: `missing_source` if it was waiting to convert, or `publish_failed` after its publish tries if it was publishing. Its R2 objects exist but nothing points at them. Upload the film again. The left-over objects cost about $0.05 a month per film until removed |
| **uploaded** | Nothing: no row | The file is an orphan on the media volume. `ops report` lists it under **review**. It is the only copy of that upload, so **keep it**, and re-upload the film through the normal flow |
| **deleted by an admin** | `ready`, pointing at objects already deleted from R2 | Playback of that film fails. Delete it again in Admin. Its R2 folder is already gone, so the delete completes |
| **failed or retried** | Its older state | The worker carries on from that state. Nothing is lost |

Never use the cleanup to remove orphans straight after a restore. Wait until each one has been explained.

## Published films: R2

### What could lose them

- An admin deleting a film or an edition. This is the normal path, and it deletes the R2 objects on purpose.
- A mistake with the R2 credentials, or a bucket-level action in the Cloudflare dashboard.
- A bug in the worker's removal code. The removal only deletes `movies/<item>/<original>/` for an original in `removing`, and is tested, but it is still code.

R2's own redundancy doesn't help against any of these. There is no second copy.

### Recovering a lost published film

Upload it again from the owner's copy, with a new upload key for the same film or episode. It is converted and published as new, and takes over from the old record. See TRANSCODING_RECOVERY.md, "Uploading a film again".

To find which films are affected after a bucket mistake, run `python -m app.media_reconcile --entries` in the worker container ([runbook §9](MEDIA_STORAGE_RUNBOOK.md)). It lists every published film that is missing or broken in R2. It is read-only.

### Protecting them better: options, none set up

| Option | Protects against | Cost | Notes |
| --- | --- | --- | --- |
| **R2 credentials scoped per job** | A leaked or misused key | Free | The worker needs write and delete on the bucket. Keep any other token read-only. Check the tokens in the Cloudflare dashboard |
| **Bucket lock rules** on `movies/` | Deletion within a set period | Free | R2 supports retention rules per prefix. **They would block admin deletes too**, so the removal flow would need a change. Not recommended without that |
| **A second copy in another bucket or provider** | Everything above | About $0.015 per GB-month more in R2, about $54 a month at 1,000 films | Doubles the storage bill. Needs owner approval |
| **The owner's copy, checked** | Everything, slowly | Free | A list of films with their file names, checked against the library once a month |

The last one is the cheapest real protection, and the decision of 29 Nov 2026 already relies on it.

## Queued uploads: the media volume

This is **the main gap.** A queued upload exists only on the 500 GB block volume at `/mnt`. A lost volume, a deleted folder or a damaged file system loses every film that hasn't been published yet: up to about 300 films with a full queue.

### Recovering them

There is nothing to restore from today. After a loss:

1. **Mount a working volume** and restart the stack: runbook §6. The worker does nothing while the volume is missing, and fails no film.
2. **List what was lost:** `ops report`. Once the volume checks pass, the worker marks each unpublished film whose files are gone as `failed`: `missing_source` when it reaches a waiting film, or `publish_failed` after its tries for one that was publishing.
3. **Upload them again** from the owner's copy. Admin → Storage shows the titles.

### Closing the gap: options, none set up

| Option | Cost | Notes |
| --- | --- | --- |
| **Keep the queue short** | Free | Upload in batches the worker can finish in a few days, about 24 films a day. Less is at risk at any moment |
| **OCI block volume backups** of the media volume | Always Free includes 5 volume backups; the space they use may be billed. **Check on Oracle's price list before relying on it** | Taken from the OCI console, or on a schedule with a backup policy. A backup is a point in time: uploads since the last one are still at risk. Restoring makes a new volume, which is then mounted in place of `/mnt` |
| **Hold queued originals in R2 until published** (brief Phase 3) | About $10 a month for a 500-film queue | Consistent with the 29 Nov decision, since originals are still deleted once published. **Not planned**: build it only if the owner asks |

Of these, a weekly OCI volume backup is the quickest to set up, if its cost turns out to be acceptable. It needs no code.

## Server settings

The settings in `/opt/veloraug/env/` hold every secret: database URLs, R2 keys, SMTP, payment keys. Losing the server without a current copy means re-issuing each of them.

- **After changing any `.env` file,** update the copy in the password manager the same day.
- **Remove** the old `*.save` and `*.bak-*` copies in `/opt/veloraug/env` (remediation plan, owner decision 7). They hold old secrets, and they aren't a backup.
- **Never** put these files in Git, R2 or an email.

### Rebuilding the server

1. A new OCI machine with the same shape, with the media volume attached. A volume restored from a backup keeps its file system UUID.
2. `infra/server-setup.sh`.
3. `bash infra/storage/install.sh --uuid <volume UUID>`, adding `--marker` if the marker check is on. It puts back the `/etc/fstab` lines, the bind mounts of `/opt/veloraug/{uploads,output,converter}`, and Docker's start guard, from the copies in [`infra/storage/`](../../infra/storage). See `infra/README.md`, "The media volume".
4. Put the `.env` files back from the password manager.
5. `infra/deploy.sh`.
6. `ops report`, and the checks in `infra/README.md`.

If the media volume survived, the queue carries on where it stopped. If it didn't, see "Queued uploads" above.

## Drills

None has been done. Each should be done once before relying on this document, then every 6 months. Record the date and the result here.

| Drill | How | Where | Done |
| --- | --- | --- | --- |
| **Database point-in-time restore** | Restore a branch to a point an hour ago. Check row counts of films, users and subscriptions against production | A disposable Neon branch, never production | not yet |
| **Database restore with the media worker** | Point a development stack at a branch restored to before a publish. Check that the worker marks the film `missing_source` and deletes nothing | Development, with the dev bucket `veloraug-dev` | not yet |
| **Server rebuild from the records** | Build a development machine from `server-setup.sh` and the password manager alone | Development | not yet |
| **Re-upload of a published film** | Upload a film again for an existing edition. Check the old version plays until the new one takes over, then is removed | Development | not yet |
| **OCI volume backup and restore**, if chosen | Back up a small test volume, restore it as a new volume, mount it and check the files | A test volume, never `/mnt` | not yet |
| **The owner's copy** | Pick 10 published films at random and find each one's original | The owner | not yet |

## Summary of gaps

1. **Queued uploads have no second copy.** Biggest risk. Cheapest fix: OCI volume backups, after checking their cost.
2. **Published films have no second copy,** and the originals are deleted. The owner's copy is the only backup, and it is unchecked.
3. **The database's point-in-time history is 6 hours.** Backup branches before risky work make up for it in part.
4. **No restore has been rehearsed.**
5. ~~No script compares the database with the bucket.~~ Done: `app.media_reconcile` ([runbook §9](MEDIA_STORAGE_RUNBOOK.md)).
