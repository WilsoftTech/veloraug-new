# Storage architecture

Where VeloraUG's media lives, and how the server keeps its media disk from filling. The lifecycle of one film is in [MEDIA_LIFECYCLE.md](MEDIA_LIFECYCLE.md). The history is in [the audit](../audits/MEDIA_STORAGE_AUDIT.md).

## Where things are

| What | Where | Lifetime |
| --- | --- | --- |
| Uploads in progress and queued originals | Media volume, `/mnt/veloraug-media/uploads` → `/opt/veloraug/uploads` → containers' `/srv/uploads` and `/srv/tusd-data` | Until published, refused or removed. **The only copy on the server, with no backup** |
| Conversion output (HLS, `download.mp4`) | Media volume, `/mnt/veloraug-media/output` → `/srv/output` | Until published |
| Published films | Cloudflare R2, `movies/<item>/<original>/` | Permanent |
| Queue, states and capacity snapshot | Neon: `media_originals`, `media_original_events`, `media_capacity`, `media_admission` | Permanent |

The boot disk holds the OS, Docker and logs only. The host's `veloraug-storage-check` stops Docker from starting without the media volume. The worker's marker check (`VELORAUG_MEDIA_ROOT_MARKER`) covers the volume going missing while containers are running.

## Two admission controls

The disk is protected at both of the points where it fills, and each has its own reserve. A full upload allowance therefore never stops queued films converting, which is what frees space.

| | Upload admission (Milestone 3) | Conversion admission (Milestone 1) |
| --- | --- | --- |
| Where | `media-hooks`, `pre-create` hook | `media-worker`, `Worker.claim()` |
| Protects against | New uploads arriving faster than conversion frees space | A conversion starting without room for its output |
| Reserve | `ADMISSION_RESERVE_BYTES`, default **100 GiB** | `CONVERSION_RESERVE_BYTES`, default 2 GiB (suggested 20 GiB) |
| When it refuses | 507 or 503 to the uploader. The key isn't used, so the upload tries again later | The original stays `received`, and a smaller one may go first |

## Upload admission

The hooks can't see the disk. So every minute the worker writes **`media_capacity`**: the free and total bytes of the media volume, and what each upload in progress still owes (declared size less its file's size on disk).

An upload whose file hasn't changed within `VELORAUG_MEDIA_RESERVATION_IDLE_SECONDS` (default 24 h) counts as **stale**: it stops holding space, and it is listed for abandoned-upload review instead. Without that rule, the 49 empty uploads from the November ingress fault would hold 87.5 GB indefinitely.

In `pre_create`, after the key is checked and claimed, and in the same transaction:

1. `pg_advisory_xact_lock(ADMISSION_LOCK)`. Admissions run one at a time, until this transaction commits its new `uploading` row.
2. Read the pause row, the snapshot, the uploads accepted since the snapshot (counted in full), and the largest original waiting to convert.
3. Work out the projected free space: free − owed − new uploads' declared bytes − workspace(max(largest waiting, this one) × `OUTPUT_RATIO`) − this upload.
4. Decide on a level, below. A refusal rolls back the transaction, including the key's claim.

| Level | When | Result |
| --- | --- | --- |
| normal | projected use < `WARN_PCT` (70%) | admitted |
| warning | ≥ `WARN_PCT` | admitted, `upload.admission_warning` logged |
| restricted | ≥ `RESTRICT_PCT` (80%) | admitted only if ≤ `RESTRICTED_MAX_UPLOAD_BYTES` (4 GiB) and fewer than `RESTRICTED_MAX_OPEN_UPLOADS` (2) are open; otherwise 507 |
| full | ≥ `CRITICAL_PCT` (90%), or projected free < `RESERVE_BYTES` | 507 |
| busy | `MAX_OPEN_UPLOADS` (20) active uploads | 503 |
| unknown | no snapshot, or older than `STALE_SECONDS` (300) | 503: the disk can't be judged |
| paused | an admin paused new uploads | 503, in every mode except `off` |

Uploads already in progress are never stopped. Their bytes go through tusd's PATCH, which doesn't call this hook.

There is no separate reservation ledger, so there's nothing to leak or reconcile. What an upload holds is derived from its row and its file: it stops counting when it finishes (its bytes are on disk), when it is removed, or once it goes stale.

The snapshot's `sampled_at` is set a minute **before** the worker reads the uploads. An upload accepted during that read is then counted twice, which only errs towards refusing. It is never counted by neither side.

**Tested:** 20 simultaneous 1 GiB uploads with room for exactly 5 gave 5 admitted and 15 refused on all 10 runs. With the lock removed, as a check that the test can catch a race, 6 to 9 got in.

### Modes

`VELORAUG_MEDIA_ADMISSION_MODE`:
- **`observe`** (default): decides, and logs `upload.admission_would_refuse`, but admits everything except a manual pause.
- **`enforce`**: refuses as in the table above.
- **`off`**: skips admission entirely.

Planned rollout: run `observe` for 48 hours, check the would-refuse log lines against `df`, then switch to `enforce`.

### Pausing new uploads

```bash
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops admission status
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops admission pause --reason "Storage maintenance" --by owner
docker compose -f infra/compose.prod.yaml exec media-worker python -m app.media_ops admission resume --by owner
```

### What the uploader sees

The browser queue (`apps/client/lib/admin/uploads`) turns a 507 or 503 at create into `TusServerWaiting`. The film keeps its draft and its unused key, shows the server's sentence ("VeloraUG's storage is nearly full… Trying again in 5 min."), and waits `uploadServerWait` (5 minutes).

For those 5 minutes the queue starts no **new** upload, so other films don't each make a draft only to be refused. Uploads already started carry on. Before this, the queue moved on to the next film after each refusal.

## Settings

Hooks (`media-hooks`, in `media.env`), prefix `VELORAUG_MEDIA_ADMISSION_`:

| Variable | Default |
| --- | --- |
| `MODE` | `observe` |
| `WARN_PCT` / `RESTRICT_PCT` / `CRITICAL_PCT` | 70 / 80 / 90 |
| `RESERVE_BYTES` | 107374182400 (100 GiB) |
| `OUTPUT_RATIO` | 3.5 |
| `RESTRICTED_MAX_UPLOAD_BYTES` | 4294967296 (4 GiB) |
| `MAX_OPEN_UPLOADS` / `RESTRICTED_MAX_OPEN_UPLOADS` | 20 / 2 |
| `STALE_SECONDS` | 300 |

Worker (`media-worker`): `VELORAUG_MEDIA_RESERVATION_IDLE_SECONDS`, default 86400, plus the settings in [MEDIA_LIFECYCLE.md](MEDIA_LIFECYCLE.md).

These are proposed starting values, not measured. With 492 GiB usable, a 100 GiB reserve puts the effective refusal point at about 80% use. Tune the values with production observations (Phase 8).

## Security

- The hooks decide only for a valid key. A request without one gets the usual 403, and learns nothing about storage or the pause.
- The snapshot and pause tables hold sizes, counts, times and a short reason only. The media role can read and write them. The editor role can read the snapshot and change the pause, ready for the dashboard. The API's own role can't see either.
- Audit events carry a reason code and the projected free bytes, never who uploaded or what.
