# VeloraUG media storage audit

Read-only audit of the production media pipeline: where disk goes, why it grows, and whether the server can take continuous bulk uploads.

| | |
| --- | --- |
| Measured | 28 November 2026, 16:43–16:50 UTC, over SSH as `ubuntu` |
| Deployed commit | `0817fd2` (merge of PR #31), read from `/opt/veloraug/deployed-commit` |
| Code reviewed | `origin/main` at `0817fd2`, not the local working branch, which is behind it |
| Method | `df`, `du` at idle I/O priority, `docker inspect/ps/stats/logs`, `sar`, and read-only SQL (`default_transaction_read_only=on`) run inside the `media-worker` container as `veloraug_media` |
| Changes made | None. Nothing was deleted, restarted, reconfigured or written on the server or in Neon |

Sizes are in decimal GB (10^9 bytes) unless they're marked GiB. `du` and `df` report GiB.

---

## 1. Executive summary

**Verdict: CRITICAL STORAGE RISK.**

The root filesystem is at 89%: 171 GiB used of 193 GiB, with about 23–26 GiB free. **95% of the used space is one directory, `/opt/veloraug/uploads`, tusd's store: 213 uploads, 162.2 GB (151 GiB).** Converting adds `/opt/veloraug/output` at 11.3 GB. Docker, logs and the OS together come to under 9 GiB.

There's no leak in the usual sense. Successful publishing does delete the local files, and no `ready` or `removed` original has a file left on disk. The disk fills because of five things together:

1. **Arrival is faster than conversion.** Over the last 48 hours, originals arrived at 2.40 an hour (2.36 GB/h) and became ready at 1.27 an hour. 144–145 originals, 133.5 GB, are queued as `received`. Each sits on local disk as the only server-side copy, because R2 doesn't keep originals since 19 November. At the current rate the backlog takes about 4.7 days to clear, if nothing new arrives.
2. **No disk-aware admission.** The `pre-create` hook checks the key and the 50 GB per-file limit, never free space. Right now 57 uploads are open with **102.4 GB declared against about 25 GB free**.
3. **Publishing and removal are starved.** The worker publishes or removes only when no `received` original is waiting. During a bulk upload that never happens. 3 converted originals (3.55 GB of sources plus 8.49 GB of HLS output) and 7 deleted drafts (14.85 GB) are stuck on disk. This is also why the queue-age metric reads 4.1 days.
4. **No cleanup of abandoned uploads.** Four partial uploads have been idle for 74–118 hours (2.80 GB). Nothing will ever remove them.
5. **The upload path has stalled since today's 16:04 deploy.** That deploy changed what sits behind `upload.veloraug.com`. Since then tusd has created 49 uploads and received **no PATCH or HEAD**, so all 49 are 0 bytes, with 87.5 GB declared. The exact cause is unverified (see A05-3). As soon as it's fixed, those 87.5 GB, plus about 5.6 GB owed on partials, will be sent to a disk with about 25 GB free.

**Recovery potential.**

| Class | Size | Details |
| --- | --- | --- |
| Confirmed safe | 1.45 GB | Docker build cache and unused images |
| Conditionally reclaimable | about 29.7 GB | Stuck `removing` and `publishing` originals, and abandoned partials. Every one needs owner approval and must go through the application's own state changes |
| Must stay | 133.5 GB | The queued originals: the only server-side copy, until each is published |

---

## 2. Production infrastructure inventory

The production stack differs from older docs and from the local branch. tusd now sits behind an API-image proxy, and FFmpeg runs in its own sandbox container.

Host:

| Item | Value |
| --- | --- |
| Host | Oracle Cloud, `veloraug-vnic`, Ubuntu 24.04 |
| CPU and memory | ARM64, 4 cores, 23 GiB RAM, no swap. This is OCI's Always Free A1 allowance in full, confirmed by the owner on 28 Nov 2026 |
| Tier | **OCI Always Free.** The free A1 allowance (4 OCPU / 24 GB) is fully used by this one VM. As far as I know, Always Free block storage is capped at about 200 GB across all boot and block volumes, so the 193 GiB boot volume is at that ceiling. A bigger disk or a second A1 worker would be paid. The 200 GB limit isn't checked against the live OCI terms |
| Disk | One ext4 boot volume. `/dev/sda1` is 193 GiB, and inodes are at 2% |
| Uptime | 7 days |
| Compose project | `veloraug`, file `/opt/veloraug/repo/infra/compose.prod.yaml`, 7 containers running |

| Container | Image | Role | Storage | Limits |
| --- | --- | --- | --- | --- |
| `veloraug-tusd-1` | `veloraug-api:prod` | Upload ingress proxy, `app.upload_proxy`, on `:8080`. The tunnel sends `upload.veloraug.com` here. It checks `Upload-Resume` tokens, caps PATCH at 50 MiB, and forwards to `tusd-storage` | none | none. No healthcheck, no access log |
| `veloraug-tusd-storage-1` | `tusproject/tusd:v2.10.1` | tusd filestore, on the internal network `tus-private` | bind `/opt/veloraug/uploads` → `/srv/tusd-data` (rw) | `-max-size` 50 GiB per upload |
| `veloraug-media-hooks-1` | `veloraug-api:prod` | tusd hooks, `app.media_hooks`: `pre-create`, `post-finish` and `pre-terminate`, as `veloraug_media` | none | healthcheck |
| `veloraug-media-worker-1` | `veloraug-media-worker:prod` | Queue, probe, publish to R2, remove (`app.media_worker`) | `uploads` rw, `output` rw, `converter` socket | `cpus: 3` |
| `veloraug-media-converter-1` | `veloraug-media-worker:prod` | FFmpeg/FFprobe sandbox, `app.media_converter`, over a Unix socket. `network_mode: none`, read-only root, all capabilities dropped | `uploads` **ro**, `output` rw, `converter` | `cpus: 3`, `mem 4g`, `pids 256` |
| `veloraug-api-1` | `veloraug-api:prod` | Public API | named volume `payment-queue` (16 kB) | healthcheck |
| `veloraug-cloudflared-1` | `cloudflare/cloudflared:2026.11.1` | Tunnel. No port is published | none | none |

Not running: `audit-exporter`, which sits behind the `security-audit` profile.

Directories under `/opt/veloraug`:

| Path | Owner | What |
| --- | --- | --- |
| `repo/` | ubuntu | Git checkout of `main` at `0817fd2`, 26 MiB |
| `env/*.env` | ubuntu, mode 600 | Settings. There are also `api.env.bak-202611231350`, `r2.env.save` and `tunnel.env.save`: copies of secrets that nothing uses (see section 10) |
| `uploads/` | opc (1000) | tusd store: `<uuid>` data file plus `<uuid>.info`. 151 GiB |
| `output/` | opc (1000) | HLS workspace per original: `<uuid>/`. 11 GiB |
| `converter/` | opc (1000) | `worker.sock` only |
| `download_files.log` | ubuntu | Log of the one-off `download.mp4` backfill on 24 November |

Remote services:

| Service | Use | State |
| --- | --- | --- |
| Cloudflare R2, bucket `veloraug` | Permanent HLS and `download.mp4`, under `movies/<item>/<original>/` | Set up: the worker logs "publishing to R2 bucket veloraug" |
| Neon Postgres, default branch | `media_originals`, the queue, plus `media_renditions` and `upload_keys` | Reachable |
| `media.veloraug.com` | Media gateway (`services/media_gateway`) in front of R2 | Not inspected. Playback doesn't touch the VPS disk |

**Storage providers.** Only Cloudflare R2 is configured. No Telegram, S3 or other storage adapter is active or present in `app/`. Originals are kept **only** on the VPS until they're published. Since 19 November nothing sends originals to R2 (`media_publisher.py:9-12, 322-323`).

Data flow:

```text
Browser (app.veloraug.com, admin) ──tus──▶ Cloudflare ──tunnel──▶ tusd (proxy, :8080)
                                                                     │  Upload-Resume token check
                                                                     ▼
                                              tusd-storage ──hooks──▶ media-hooks ──▶ Neon
                                                  │ writes /opt/veloraug/uploads/<id>
                                                  ▼
 media-worker ──claims 'received'──▶ media-converter (FFmpeg, no network)
      │                                   writes /opt/veloraug/output/<id>/
      └── publish ──▶ R2 movies/<item>/<id>/…  ──▶ Neon 'ready' ──▶ deletes local source + output
```

---

## 3. Actual deployment directory

`/opt/veloraug/repo/infra`, Compose project `veloraug`, config file `compose.prod.yaml`. `docker compose ls` from the home directory fails because no Compose file is there. Run Compose from `/opt/veloraug/repo` with `-f infra/compose.prod.yaml`. `/home/ubuntu/veloraug` doesn't exist and never did, according to `infra/README.md`.

---

## 4. Current storage breakdown

### 4.1 Filesystem reconciliation

| Area | Size (GiB, `du`) | Share of 171 GiB used |
| --- | ---: | ---: |
| `/opt/veloraug/uploads` | 151 | 88% |
| `/opt/veloraug/output` | 11 | 6.4% |
| `/var/lib/containerd`: images, layers, build cache | 3.6 | 2.1% |
| `/usr` | 3.3 | 1.9% |
| `/var`, other: journal 210 MiB, apt, snapd, log | 1.0 | 0.6% |
| `/home` | 0.43 | 0.3% |
| `/opt/unified-monitoring-agent` (OCI agent) | 0.35 | 0.2% |
| `/opt/veloraug/repo` and `env` | 0.03 | — |
| **Sum** | **≈170.7** | ≈ `df` Used 171 GiB. The rest is filesystem metadata |

No deleted-but-open files: `lsof +L1` returned nothing over 10 MiB. Docker volumes hold 16 kB. Container logs are rotated, at under 400 kB each.

### 4.2 `/opt/veloraug/uploads` by database state

Every upload on disk was matched to its `media_originals` row. Each file is complete when its bytes on disk equal the declared `size_bytes`.

| Category | DB state | Files | Bytes on disk (GB) | Retention purpose | Recoverable elsewhere? | Cleanup |
| --- | --- | ---: | ---: | --- | --- | --- |
| Complete sources awaiting conversion | `received` | 145 | 133.54 | Input to the queue | **No** server-side copy. The owner may hold their own (unverified) | **Unsafe** |
| Converted, awaiting publish | `publishing` | 4 → 3 after 16:47 | 4.48 → 3.55 | Publish checks the source exists | No | Conditional: after a verified publish |
| Deleted drafts, never published | `removing` | 7 | 14.85 | None. The owner deleted these drafts | Not needed | **Conditional**: through `Publisher.remove`, with approval |
| Partial, idle over 72 h | `uploading` | 4 | 2.80 | None while abandoned | Only by re-upload | **Conditional**: needs owner confirmation |
| Partial, interrupted by the 16:04 deploy | `uploading` | 4 | 6.52 | Resume | Only by re-upload | **Unsafe** while resumable |
| Empty, created after the deploy | `uploading` | 49 | 0.00 (87.5 declared) | Resume | n/a | Frees nothing |
| Files without a DB row, or `.info` without data | — | 0 | 0 | — | — | — |
| `ready` or `removed` with a local source | — | 0 | 0 | — | — | — |
| **Total** | | **213** | **162.19** | | | |

The 4 abandoned partials:

| Upload | Uploaded | Idle |
| --- | --- | ---: |
| `b3ccd550` | 1.09 of 1.33 GB | 118 h |
| `72267e6c` | 0.45 of 1.24 GB | 118 h |
| `e83f4c00` | 0.06 of 1.36 GB | 118 h |
| `6ca251f6` | 1.20 of 1.48 GB | 74 h |

The 4 deploy-interrupted partials: `adc15691` 2.86 of 3.01 GB, `e24033a9` 2.20 of 2.30 GB, `4bc35198` 1.09 of 1.61 GB, and `91f82b52` 0.37 of 2.55 GB.

### 4.3 `/opt/veloraug/output`

| Original | DB state | Size (GB) | Original size (GB) | Output ÷ original |
| --- | --- | ---: | ---: | ---: |
| `cd56981b` | `publishing`, since 25 Nov, last change 26 Nov 16:07 | 3.57 | 1.78 | 2.0× |
| `95cd17c7` | `publishing`. Published at 16:47 and deleted | 2.77 | 0.93 | 3.0× |
| `ce6dc81e` | `publishing`, progress 78%, last change 15:57. The 16:04 deploy cut it off | 2.55 | 0.82 | 3.1× |
| `7e67ed7f` | `publishing`, since 24 Nov 14:25 | 2.37 | 0.95 | 2.5× |
| Active conversion | `converting` | grows at roughly 40–80 MB/min while FFmpeg runs | | |

No failed-job artifacts exist: there are 0 `failed` or `refused` rows. No orphaned output folders exist.

---

## 5. Root cause of storage accumulation

**Established:**

- **Throughput deficit.** Bulk uploading from 24 to 28 November brought 46–89 originals a day, against 13–30 completions a day. The local queue is the backlog, and it can only live on the VPS. See section 8.
- **Unbounded admission.** Nothing ties an upload to free disk (A04).
- **Starvation.** Cleanup-producing work, publishing and removal, has the lowest priority. That holds 26.9 GB of data that could otherwise go, and inflates the queue-age metric (A02-2, A07-2).
- **No reconciliation of abandoned uploads** (A05).

**Not a cause.** Logs, Docker, journal, deleted-open files and inodes are all small.

**Unresolved: why upload data stopped reaching tusd after the 16:04 deploy (A05-3).** Today it stops growth, but once it's fixed it will release 93 GB of pending uploads at once.

---

## 6. Existing media lifecycle

| # | Step | Implemented where | Status |
| --- | --- | --- | --- |
| 1 | Admin makes a draft, then gets a one-use upload key | `admin.py` `POST /drafts`, `newKey` | ✅ |
| 2 | Upload through the proxy (resume token) to tusd-storage | `upload_proxy.py`, `upload_resume.py` | ⚠ broken since 16:04 (A05-3) |
| 3 | `pre-create`: key is claimed once, `media_originals` row in `uploading`, tusd ID = original ID | `media_hooks.py:181-232` | ✅ no disk check |
| 4 | `post-finish` → `received` | `media_hooks.py:234-262` | ✅ |
| 4b | Missed hook → worker sweep | `media_worker.py:607-636` | ❌ broken (A05-2) |
| 5 | Claim the oldest `received` with `FOR UPDATE SKIP LOCKED` → `checking` | `media_worker.py:638-653` | ✅ |
| 6 | FFprobe (refused → source deleted) | `:812-838` | ✅ |
| 7 | One FFmpeg pass makes every rung as 6 s fMP4 HLS. Up to 3 attempts, each starting the output again | `:736-774` | ✅ |
| 8 | `download.mp4` per rung, remuxed and length-checked | `:776-810` | ✅ |
| 9 | Upload to R2: segments, then playlists, then master | `media_publisher.py:306-321` | ✅ |
| 10 | Verify: size of every uploaded object (`HEAD`) | `:325-331` | ⚠ size only (A02-3) |
| 11 | DB: renditions, replaced original → `removing`, this → `ready` | `:333-374` | ✅ |
| 12 | Delete local output, source and `.info` | `:378-380` | ✅ not crash-safe (A02-4) |
| 13 | Deleted edition → `removing` → R2 and local deleted → `removed` → rows purged | `purge_deleted_editions`, `Publisher.remove` | ⚠ starved (A02-2) |

Series episodes use exactly the same path: an episode is an item with its own original. Nothing in storage handles episodes differently.

---

## 7. Findings

Severity scale: Critical, High, Medium, Low, Informational.

### A01 — Where media accumulates

**A01-1 · Critical · Queued originals fill the disk**

| | |
| --- | --- |
| Service | tusd-storage, media-worker |
| Location | `/opt/veloraug/uploads` |
| Observed | 145 complete `received` originals, 133.5 GB, waiting. The oldest was created 26 Nov 11:28. Median wait from upload to ready over the last 3 days is 49 h, p90 57.5 h |
| Expected | Local disk holds only what's in flight. Queued sources wait in object storage |
| Evidence | §4.2, plus the DB state counts |
| Root cause | Arrival is 2.4/h and completion 1.27/h. The only server-side copy of a queued original is on the VPS |
| Impact | About 25 GB of headroom. If uploads resume, it fills in about a day |
| Remediation | Phase 0 (stabilise), Phase 2 (remote source storage), Phase 5 (throughput) |
| Verified when | Queued source bytes on the VPS are bounded by configuration, not by upload volume |

**A01-2 · Informational · Non-media usage is small and healthy**

Docker uses 2.0 GB of images (620.7 MB reclaimable) and 2.06 GB of build cache (833.9 MB reclaimable). The journal is 209 MiB, and container logs are capped at 5 × 20 MB each. Inodes are at 2%. Nothing is deleted-but-open. No action is needed beyond an optional, approved prune.

### A02 — Verified remote upload and automatic cleanup

**A02-1 · Informational · The success path cleans up correctly**

After a successful publish, `media_publisher.py:378-380` deletes the output folder, the source and the `.info`. Verified: 0 `ready` or `removed` originals have local files. `95cd17c7` was published at 16:47:15 and its 0.93 GB source and 2.77 GB output were gone straight after.

**A02-2 · High · Publishing and removal are starved by new work**

| | |
| --- | --- |
| Service | media-worker |
| Location | `media_worker.py:953-973` (`run_once`) |
| Observed | `run_once` claims a `received` original first. It only looks at `publishing` (`_due`) and `removing` when nothing is claimable. 2 `publishing` rows have waited since 24–25 Nov, and 7 `removing` rows since 26 Nov 17:44 (14.85 GB). A publish interrupted by a deploy (`ce6dc81e`) waits behind the whole queue |
| Expected | Work that frees disk (publish, remove) goes before work that uses it (convert) |
| Root cause | Priority order in `run_once`. Retry state is held only in memory (`self.retries`), so a restart clears the back-off and the count |
| Impact | 26.9 GB held needlessly. A deleted draft's files stay in R2 and on the VPS for days. The queue-age metric is misleading (A07-2) |
| Remediation | Phase 1: publish and remove first, with a cap. Persist attempts in the database |
| Verified when | With a `received` backlog, a due `publishing` or `removing` original is handled within one cycle |

**A02-3 · Medium · Remote verification checks size only**

| | |
| --- | --- |
| Location | `media_publisher.py:325-331` |
| Observed | Every object uploaded is `HEAD`-checked for `ContentLength`. Nothing checks content (MD5, ETag or a checksum) or that every segment a playlist names exists in R2. Checksums are turned down to `when_required` (`:160-161`). The upload order (segments, then playlists, then master) and the local `download.mp4` length check are sound |
| Expected | A content check per object, or at least per file, and a check that the playlist and the R2 listing agree |
| Impact | A corrupt but full-size upload is unlikely but possible. Because the source is deleted straight after, the only way back is a re-upload |
| Remediation | Phase 1: send `ChecksumSHA256` or Content-MD5 on upload, and compare a list of the prefix with the local file set before committing |
| Verified when | A test with a tampered object fails publishing |

**A02-4 · Medium · Cleanup isn't crash-safe or reconciled**

| | |
| --- | --- |
| Location | `media_publisher.py:333-380` |
| Observed | The DB moves to `ready` and only then are local files deleted. A crash or deploy in between leaves the files forever: nothing looks for local files whose original is `ready` or `removed`. `shutil.rmtree(..., ignore_errors=True)` hides any failure. Re-publishing is idempotent, since keys are fixed per original and overwrite. Deletion is limited to `<upload_dir>/<uuid>` and `<output_dir>/<uuid>`, where the IDs come from the DB, so a deletion can't escape the media folders |
| Expected | A periodic reconciler that deletes local files for `ready` or `removed` originals, and logs failures |
| Impact | A slow, invisible leak at every deploy, where containers are recreated mid-publish. Not happening today (0 found) |
| Remediation | Phase 1 reconciler |
| Verified when | Killing the worker between commit and delete, then running the reconciler, leaves no files |

**A02-5 · Low · Originals aren't kept anywhere after publishing**

This was decided on 19 November (`media_publisher.py:9-12`): "the owner keeps their own copy". The decision is recorded in code, but there's no check that the owner really has a copy. Reprocessing means re-uploading, or converting again from the published 1080p (a generation loss). This is the owner's decision. The roadmap keeps it optional (Phase 2).

### A03 — Remote storage for queued sources

**A03-1 · High · Queued and in-progress sources exist only on the VPS**

| | |
| --- | --- |
| Observed | tusd uses `filestore` in `/srv/tusd-data`, according to the `.info` field `Storage.Type`. R2 holds only published HLS and `download.mp4`. Playback never reads the VPS: a `ready` original has no local files, and playback goes through `media.veloraug.com` to R2 |
| Expected | Sources wait in object storage, and the VPS holds only the active workspace |
| Impact | VPS disk size caps queue length. Losing the disk loses every unpublished upload |
| Remediation | Phase 2: tusd `s3store` pointed at a separate R2 bucket, or a post-finish transfer. Compared in the remediation plan |

**A03-2 · Informational · Provider facts**

R2 is set up with `upload_file` multipart transfers in 64 MiB parts, 4 at a time, with 5 retries. R2's prices, as far as I know (verify before relying on them): $0.015 per GB-month Standard, $0.01 Infrequent Access, Class A $4.50 per million, Class B $0.36 per million, no egress charge. Multipart limits: 5 MiB–5 GiB per part, up to 10,000 parts. So the 50 GiB tus limit fits with 64 MiB parts. Rough current R2 footprint, from `media_renditions`: 226 GB of streamed HLS, plus about the same again in `download.mp4`, so about 450 GB, or about $7 a month. **This is unverified: the bucket wasn't listed.**

### A04 — Disk-aware upload admission

**A04-1 · Critical · No disk check at admission**

| | |
| --- | --- |
| Service | media-hooks, tusd-storage |
| Location | `media_hooks.py:181-232` (`pre_create`). tusd has `-max-size=53687091200` |
| Observed | `pre_create` checks partial or final uploads, the declared size (required, at most 50 GiB) and the key. It never checks free space, reserved bytes, queued or workspace needs, inodes, or the number of concurrent uploads. 57 open uploads declare 102.4 GB, against about 25 GB free |
| Expected | Admission reserves `declared size + workspace estimate` against `free − OS reserve − existing reservations`, and refuses with a clear message when it doesn't fit. Existing uploads continue |
| Root cause | Never designed in |
| Impact | Many uploads can each be accepted and together run the disk out of space. tusd writes, Neon, the converter and `download.mp4` joins would all fail together. The worker's guards only protect conversion: `MIN_FREE_BYTES` 1 GiB and `MAX_OUTPUT_BYTES` 80 GiB, at `media_worker.py:58-59` and `:514-517` |
| Remediation | Phase 3 |
| Verified when | A load test: N concurrent creates whose sizes add up to more than the headroom. Exactly the ones that fit are accepted, with no race |

**A04-2 · High · The 50 GiB per-file limit doesn't fit this disk**

Measured output is 2.0–3.1× the original (HLS 1.34× plus `download.mp4`). A legitimate 50 GiB upload would need about 150–200 GiB of workspace, which is more than the whole disk. `MAX_OUTPUT_BYTES` would stop it late, after hours of conversion. Remediation (Phase 3): a configurable cap based on measured ratios. The p90 original is 2.05 GB and the largest seen is 3.77 GB.

**A04-3 · Medium · Concurrency is enforced only by the client**

`maxParallel = 2` is set in the browser queue (`upload_queue.dart:370`). Nothing on the server limits concurrent uploads per admin or overall. Several tabs or admins multiply it. Remediation: Phase 3.

### A05 — Abandoned and inconsistent uploads

**A05-1 · High · No expiry or cleanup of abandoned uploads**

| | |
| --- | --- |
| Observed | tusd v2 filestore has no expiry flag set, and the app has no reconciler. 4 partials idle for 74–118 h (2.80 GB) stay forever. Resume tokens last 14 days (`upload_resume.py:8`), so an upload can be resumed for 14 days, but nothing ends it after that. `pre-terminate` lets the uploader remove an unfinished upload (`media_hooks.py:149-179`), which is correct and race-safe because it's keyed on `state='uploading'` |
| Expected | A configurable idle expiry (for example, past the resume-token lifetime, or a shorter one the owner sets) that protects active uploads, with a dry run, an audit log, and the `removed` state written before the files go |
| Impact | A slow leak. The bigger issue is the declared-but-unsent liability (A04-1) |
| Remediation | Phase 4 |

**A05-2 · Medium · The missed-hook sweep can never fire**

| | |
| --- | --- |
| Location | `media_worker.py:620-627` |
| Observed | The sweep compares `.info["Offset"]` with `size_bytes`. tusd v2's filestore never updates `Offset` in `.info`: it works out the offset from the data file's size. Verified: **all 213 `.info` files have `Offset: 0`**, including 156 complete uploads |
| Expected | Compare `stat(<id>).st_size` with `size_bytes`, and also check that nothing has been written for a while, so a file still growing isn't taken |
| Impact | An upload whose `post-finish` hook failed (for example, Neon briefly unreachable, with `-hooks-http-retry=0`) stays `uploading` with a complete file forever. None today |
| Remediation | Phase 4. A one-line fix plus a test against a real tusd `.info` |

**A05-3 · Critical (operational) · Upload data has stopped reaching tusd since the 16:04 deploy (cause unverified)**

| | |
| --- | --- |
| Service | `tusd` (upload proxy), browser upload queue |
| Observed | Since the containers were recreated at 16:04:12, tusd-storage has logged 49 `UploadCreated` and 1,068 `OPTIONS` requests, and **no `PATCH` and no `HEAD`**. All 49 new uploads are 0 bytes, one per film ("VJ Ice P.…", "VJ Junior.…"), in pairs, about every 1–2 minutes. The 4 uploads in progress at 16:00–16:03 stopped and haven't continued |
| Ruled out | (a) A stale web build: the live `main.dart.js` contains the `Upload-Resume` code. (b) A resume key mismatch between the API and the proxy: the SHA-256 fingerprints match, compared inside the containers. (c) CORS on the preflight: it allows `Upload-Resume` |
| Consistent with | The proxy returning 401 (from `permits()`) or 411 (no `Content-Length`) before forwarding. The client's `_retryLater` (`upload_queue.dart:806-807`) then frees a slot, and the next film is created (`:690`). That explains one new upload per film and no duplicates per item. The proxy runs `--no-access-log` and the API logs no access lines, so I couldn't confirm the status code from the server |
| Impact | Admin uploads don't work. Every film burns an upload key and leaves a 0-byte draft upload. **When fixed, 87.5 GB declared for these, plus 5.6 GB still owed on partials, will arrive at a disk with about 25 GB free** |
| Remediation | Phase 0: pause the browser queues and **don't fix ingress before admission control exists**. Diagnose in staging, or with a short, approved access log on the proxy |
| Verified when | A test upload through `upload.veloraug.com` resumes after a forced disconnect, and tusd logs the PATCHes |

**A05-4 · Low · No duplicate-upload detection**

Every attempt makes a new original. A replaced `ready` original is removed only after the new one publishes (`media_publisher.py:357-366`), which is correct. Re-dropping the same file isn't detected on the server.

### A06 — Failed transcoding recovery

**A06-1 · Medium · Failed originals keep their source with no retry or cleanup**

| | |
| --- | --- |
| Location | `media_worker.py:875-885`, `929-936` |
| Observed | On conversion failure, the output is removed (`rmtree`) and the state becomes `failed`, but **the source is kept**. No admin action requeues a `failed` original: none found in `admin*.py`. No job deletes the source after a retention period. On a publish failure (3 attempts, in memory) the state becomes `failed` and both the source and output are kept. Today there are 0 `failed` rows |
| Expected | Failed sources are kept for a set retention period, and an admin can **Retry**, which sets the state to `received`, or **Discard**, which sets it to `removing` |
| Impact | Each failure keeps a few GB with no end date. A recoverable failure still needs a re-upload |
| Remediation | Phase 4 |

**A06-2 · High · Recovery assumes a single worker, with no lease or heartbeat**

| | |
| --- | --- |
| Location | `media_worker.py:594-605` (`recover`) |
| Observed | At start-up, **every** `checking` or `converting` row is reset to `received`. With one worker that's correct. A second worker would reset the first one's work mid-conversion. `claim()` uses `SKIP LOCKED`, but the lock ends when the claim's transaction does, so it gives no protection during a conversion that takes 30–90 minutes. There's no `locked_by`, `heartbeat_at`, attempt count or dead-letter state. Conversion restarts from zero after a restart: `95cd17c7` was converted again in full after the 16:04 deploy |
| Impact | Blocks horizontal scaling (A07). Every deploy wastes up to one film's conversion |
| Remediation | Phase 5: lease columns, heartbeat, stale-lease recovery, and an `attempts` column |

**A06-3 · Informational · What's already sound**

- Retries: 3 FFmpeg attempts, and each one deletes and rebuilds the output folder, so retries don't duplicate output.
- Watchdogs: 12 h wall time, 10 min idle, output-size and free-space limits.
- Isolation: the converter sandbox is good for security. Each original has its own workspace.
- Refused files: the source is deleted at once.
- Disk exhaustion: conversion stops at under 1 GiB free and is marked `failed`, with the source kept.

### A07 — Worker concurrency and queue management

**A07-1 · High · Throughput is about half the bulk arrival rate**

| Measure | Value | Source |
| --- | --- | --- |
| Pending (`received`) | 145 (133.5 GB, mean 0.92 GB) | DB |
| Active | 1 converting | DB, `docker top` |
| Publishing / removing (starved) | 4→3 / 7 | DB |
| Ready / removed | 126 / 2 | DB |
| Failed / refused | 0 / 0 | DB |
| Completions, last 48 h | 1.27 per hour (about 30 per day) | `ready_at` |
| Arrivals (complete), last 48 h | 2.40 per hour, 2.36 GB per hour | `created_at` |
| Conversion speed | 0.78 s per second of film, 1080p source, 3 rungs, 3 cores | Worker log, 1 sample. Older logs were lost with each recreate |
| Publish time | 7 min 56 s for 2.77 GB, 1,366 objects | Worker log |
| Average film | 80 min, 1.35 GB (p90 2.05 GB, max 3.77 GB) | `ready` rows |
| Estimated clearance | about 114 h (4.7 days) with no new arrivals | 145 ÷ 1.27 |

The worker is strictly serial: one original at a time, with publishing done inline after conversion. FFmpeg has no `-threads` flag, so x264 uses every core it's given (`cpus: 3`), and was measured at 298–340% CPU. Host CPU has averaged 56–60% a day since 25 November (`sar`). RAM isn't under pressure: FFmpeg uses about 480 MiB RSS, with 22 GiB available. Disk I/O pressure is near zero (`/proc/pressure/io` avg300 0.41%). CPU pressure is high while converting (`some` avg10 62%), which is expected.

**Conclusion.** The bottleneck is CPU for x264. Disk I/O and RAM aren't limits. A second concurrent conversion on this 4-core host wouldn't add throughput: both would share the same 3 cores and take cores from the API. The cheap wins are pipelining the publish (about 8–10 minutes a film, about 10%) and putting cleanup first. A real step up needs more cores, from a second worker machine, which requires the lease work in A06-2.

**A07-2 · Medium · The queue-age metric is wrong**

`report_capacity` (`media_worker.py:975-989`) reports the oldest `updated_at` over `received`, `checking`, `converting` and `publishing`. The 354,135 s (4.1 days) comes from the starved `publishing` row `7e67ed7f`, last changed 24 Nov 14:25. The oldest eligible `received` row has been waiting about 52 hours. Remediation (Phase 6): separate gauges per state, by `created_at`, with publishing age reported on its own.

**A07-3 · Low · Queue fairness**

The queue is FIFO by `created_at`. There's no priority: a single urgent film waits behind the whole bulk batch. Nothing starves except publishing and removal (A02-2). Remediation: an optional priority column (Phase 5).

### A08 — Disk monitoring and alerts

**A08-1 · High · Metrics exist, but nothing reads them or alerts**

| | |
| --- | --- |
| Observed | Every 60 s the worker writes JSON audit events `worker.queue_age` and `worker.disk_headroom` to stdout. Those end up only in rotated Docker logs (100 MB per service). The `audit-exporter` isn't running. No Prometheus, node_exporter, alerting rules or notification channel exists. The OCI Unified Monitoring Agent is installed but its use isn't configured for this. `sysstat` collects CPU and disk I/O, but not filesystem usage (`sar -F` has no data) |
| Expected | Alerts with context for free space, how fast it's falling, time to full, queue depth by state, stuck states, worker heartbeat, R2 errors and cleanup failures |
| Impact | The disk reached 89% without any alert |
| Remediation | Phase 6: application-native first, with OCI Monitoring alarms or a notification channel, and no new servers |

### A09 — Admin storage dashboard

**A09-1 · Medium · No storage or queue view for admins**

The admin interface (`apps/client/lib/admin/`) has Drafts with per-original progress and `queue_position` (`admin_catalogue.py:521-599`), Library, VJs, Payments and Settings. No endpoint or screen shows disk, the queue by state, reservations, starved work or cleanup candidates. The admin API uses the `veloraug_app` and `veloraug_editor` roles. Disk facts live only in the worker's container, so a dashboard needs the worker to publish a snapshot (for example, a `media_worker_status` row) that the API can read. The API mustn't mount the media folders. Specification: remediation plan, Phase 7.

---

## 8. Queue and worker performance analysis

At 0.78 s of conversion per second of film, plus about 8 minutes to publish, an average 80-minute film takes about 70 minutes, which allows about 20 films a day. The measured 30 a day is higher because recent originals are shorter: the queue averages 0.92 GB and today's ready originals 45 minutes. Bulk days brought 46–89 originals. With the current design a backlog can only grow, and every waiting original costs local disk at about 0.92–1.35 GB each.

| Lever | Expected gain | Cost and risk |
| --- | --- | --- |
| Publish and remove first (A02-2) | Frees disk at once. No throughput gain | Low |
| Pipeline publishing alongside the next conversion | About 10% | Low–medium. R2 upload competes lightly for CPU |
| Sources in R2 (Phase 2) | Removes the disk limit on queue length | Medium |
| x264 `superfast` instead of `veryfast` | About 20–30% faster, files a few % larger, slightly lower quality (unmeasured here) | Needs an A/B test on VJ files |
| A second worker machine (after leases) | About 2× throughput | Ongoing cost. The OCI free A1 allowance is fully used by this server (confirmed), so a second worker means a paid OCI shape or another provider |

---

## 9. Storage scalability analysis

Measured over 126 ready originals:

| Measure | Value |
| --- | --- |
| Original bitrate | 281 kB per film-second, about 1.0 GB per hour of film |
| HLS streamed | 1.34× the original, about 1.36 GB per hour |
| `download.mp4` | About the same as HLS again. Downloads are kept files in every quality, by the owner's choice |
| Permanent R2 total | About 2.7× the original: about 3.6 GB per average 80-minute film, about 2.7 GB per hour of content |
| Peak local workspace per film | Source plus output, at 3.0–4.1× the source. About 5.5 GB at the average, about 8.4 GB at p90, about 15.5 GB at the 3.77 GB maximum |

Series episodes follow the same per-hour figures: a 45-minute episode needs about 2.0 GB in R2 and about 3 GB of peak workspace.

Capacity projections, by library size. Assumes the current mix, R2 Standard at $0.015 per GB-month, and unverified prices:

| Library | Permanent R2 (HLS + download) | R2 storage per month | Class A ops to publish (≈1,400 objects/film) | Local disk needed, current design (all queued at once) | Local disk needed, remote-source design |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 films | ≈0.36 TB | ≈$5 | ≈$0.6 one-off | ≈135 GB (fits barely) | ≈20 GB workspace + reserve |
| 500 | ≈1.8 TB | ≈$27 | ≈$3 | ≈675 GB ❌ | ≈20 GB |
| 1,000 | ≈3.6 TB | ≈$54 | ≈$6 | ≈1.35 TB ❌ | ≈20 GB |
| 5,000 | ≈18 TB | ≈$270 | ≈$32 | ≈6.8 TB ❌ | ≈20 GB (+ per extra worker) |
| 10,000 | ≈36 TB | ≈$540 | ≈$63 | ≈13.5 TB ❌ | ≈20 GB |

In the remote-source design, sources wait in R2 at about 1.35 GB each, and are deleted after publishing unless the owner keeps them. A queue of 500 films is then about 0.68 TB, about $10 a month while it waits.

**Practical capacity today.** Allow 15 GB for the OS, Docker and logs, and 16 GB for one worst-case workspace. That leaves about 160 GB for queued sources, about 120–170 films. The reported speed of about 40 MB/min is the output growing during conversion, which is freed at publish. During bulk uploads the net growth was about 1.1 GB/h, or 26 GB a day. With about 25 GB free and uploads flowing, **the disk would fill in about a day**. With uploads stalled as they are now, it's shrinking by about 1.3 GB/h.

**Scaling without growing the VPS disk.** Yes, once sources wait in object storage. Local disk then depends only on worker concurrency, at the per-film workspace size, not on library size or backlog. A larger boot volume would only postpone the problem. On Always Free it also isn't free: the volume is already at the roughly 200 GB block storage cap. That makes remote source storage (Phase 2) the only way to scale that stays on free compute.

---

## 10. Security and operational risks

| Risk | Severity | Note |
| --- | --- | --- |
| Disk full takes down tusd, conversions and the API host together | Critical | One root volume holds everything |
| Unpublished uploads exist only on the VPS | High | A disk or VM loss loses 133.5 GB of work. Owner copies are unverified |
| Upload ingress outage since 16:04 | Critical (ops) | A05-3. Fixing it without admission control would fill the disk |
| Upload keys burned in the retry loop | Medium | One key per film per attempt. The drafts look "uploading" to admins |
| Unused secret copies in `/opt/veloraug/env` (`*.save`, `*.bak-*`) | Low | Mode 600, owned by `ubuntu`. Remove after the owner confirms. Rotate if their contents differ from the live files |
| The proxy logs no access lines | Low | Good for privacy, but it hides outages like A05-3. Log the method, status and upload ID only, never headers |
| Every deploy cuts off in-flight conversions and publishes | Medium | `95cd17c7` was converted again in full. `ce6dc81e` was left mid-publish |

What's sound: the converter sandbox, upload keys hashed and used once, signed resume tokens, R2 credentials only in the worker, hook secret auth, and no exposed ports.

---

## 11. Immediate safe operational recommendations

The commands are in the remediation plan, Phase 0. In order:

1. **Pause all admin browser upload queues**, in every tab and for every admin. Don't diagnose or fix the ingress fault (A05-3) in production until a disk guard is in place.
2. **Watch, read-only:** `df`, the queue by state, and worker progress.
3. **With approval:** publish the 3 starved `publishing` originals and remove the 7 `removing` ones, through the application's own `Publisher`. That frees about 26.9 GB.
4. **With approval:** `docker builder prune` and `docker image prune` for 1.45 GB.
5. **With owner confirmation:** end the 4 uploads idle for more than 72 hours (2.80 GB) through the `removed` state.
6. **Hold** further bulk uploads until free space is at least 60 GB, or Phase 3 is deployed.

---

## 12. Evidence and verification limitations

- **Worker logs from before 16:04 on 28 November were lost**, because the containers were recreated. Throughput history comes from DB timestamps, plus one logged conversion.
- **Why HEAD and PATCH fail (A05-3) isn't confirmed.** There are no proxy or API access logs, and I didn't create a test upload because that would change state.
- **R2 bucket size and objects weren't listed.** The R2 figures come from `media_renditions`.
- R2 and OCI prices are from my own knowledge, not checked live.
- I didn't inspect the media gateway (`services/media_gateway`) or the series-specific admin flows. Storage treats episodes the same way, by code reading.
- The OCI Always Free status was confirmed by the owner (28 Nov 2026). The exact block storage cap of about 200 GB hasn't been checked against the current OCI terms.
- The numbers are a snapshot. During the audit, `95cd17c7` published (16:47), and `d283ceb7` began converting.

---

## 13. Final production readiness verdict

**CRITICAL STORAGE RISK. Not ready for continuous bulk uploads.**

Playback and the publish path are sound, and today the disk is shrinking only because uploads are broken. The design can't hold a backlog bigger than the VPS disk, and nothing stops one. Fix the order of work (Phase 0–1) and admission (Phase 3) before uploads are re-enabled. Remote source storage (Phase 2) is what removes the limit.

---

## 14. Addendum, 29 November 2026: after the boot disk filled

Sections 1–13 describe 28 November, when everything was on the 193 GiB boot disk. Since then the boot disk filled completely, and media moved to a dedicated 500 GB block volume. This addendum records what changed and what a second, code-level review of `origin/main` at `0817fd2` found. **This addendum is a code review only.** I didn't connect to the server; the production figures below are the owner's, as given in the brief.

### 14.1 Current storage layout (owner-reported, not re-measured)

| Item | Value |
| --- | --- |
| Media volume | Mounted at `/mnt`, UUID `5092d0f3-98e9-43a1-bb9d-5b0467399635`, 492 GiB usable, 185 GiB used (about 38%) |
| Physical folders | `/mnt/veloraug-media/{uploads,output,converter}` |
| Bind mounts (unchanged for Compose) | `/opt/veloraug/{uploads,output,converter}` → containers' `/srv/{uploads,output,converter}` and `/srv/tusd-data` |
| Boot disk | 193 GiB, 8.2 GiB used |
| Docker start guard | `/usr/local/sbin/veloraug-storage-check`, through `/etc/systemd/system/docker.service.d/veloraug-storage.conf` |
| Backups | **None assumed.** The boot-disk copies were deleted after a checksum-verified migration |

The 500 GB block volume goes past the roughly 200 GB Always Free block storage cap recorded in §2, so it is probably billed. That needs checking against the OCI invoice.

### 14.2 The incident, explained from the code

The owner saw `Media conversion exceeded its output limit.` and the worker failing over and over. In `0817fd2` that message has two causes, in `stream_process` (`app/media_worker.py`, watchdog `supervise`): output above `MAX_OUTPUT_BYTES` (80 GiB) **or** free space below `MIN_FREE_BYTES` (1 GiB). The logs showed under 1 GiB free, and no single film comes near 80 GiB (the largest seen is 3.77 GB), so the cause was free space. Then:

1. The watchdog kills FFmpeg within a second, and the converter returns the error.
2. `process()` marks the original **`failed`**. Nothing in the code ever moves a `failed` original back to `received` (A06-1).
3. The worker claims the next `received` original at once, and it fails the same way.

So a full disk doesn't just stop the queue. **It works through the queue, marking each original `failed`.** Their sources are kept (`process()` keeps the source on a conversion failure), so they can be recovered. How many were marked this way is unknown until this read-only query is run:

```sql
select count(*), round(sum(size_bytes)/1e9,1) as gb
from public.media_originals
where state = 'failed' and reason = 'Media conversion exceeded its output limit.';
```

The restarts themselves are consistent with Docker on a full root filesystem failing to write container logs and state. The code doesn't explain them on its own.

### 14.3 New findings

**A10-1 · Critical · A converter restart refuses and deletes the original**

| | |
| --- | --- |
| Location | `media_worker.py` `process()`, `except (Refused, ConversionFailed, subprocess.TimeoutExpired, OSError)` around `self.probe(source)`. `media_converter.execute` |
| Observed | The worker reaches FFprobe through the converter's Unix socket. While the converter is restarting (a deploy, an OOM kill at its 4 GiB limit, or `restart: unless-stopped` after a crash), `socket.connect` raises `FileNotFoundError` or `ConnectionRefusedError`. Both are `OSError`, which `process()` treats as a refusal: state `refused`, reason "Could not probe the media.", and **`source.unlink()`**. A probe that times out after 300 s is handled the same way |
| Impact | An upload's only copy is deleted because the converter was briefly unavailable. Not seen in the logs available, but nothing prevents it |
| Fixed in | Milestone 1: only `Refused`, an actual verdict from FFprobe, deletes the file. A converter that can't be reached raises `ConverterUnavailable` and the original is retried with backoff. A probe timeout fails the original and keeps its source |

**A10-2 · Critical · Running out of disk fails the whole queue, permanently**

See 14.2. Fixed in Milestone 1:
- The watchdog and `make_download_files` report `insufficient_storage` separately from `output_limit`.
- `insufficient_storage` (and `ENOSPC` in the worker) puts the original back in the queue without counting it as a failure.
- `claim()` takes only an original whose estimated output fits: `free − conversion_reserve_bytes ≥ size × output_ratio`.

**A10-3 · Critical · A missing media volume fails every queued original**

If `/mnt` isn't mounted, or a bind mount points at an empty folder, `/srv/uploads` still exists but is empty. Every `claim()` then reaches `if not source.is_file()` and marks the original `failed`: "The uploaded file is missing." The host script stops Docker from *starting* without the mount. It doesn't protect against the mount going away while containers run, or against a wrong mount. Fixed in Milestone 1:
- `Worker.storage_problem()` checks that each media root exists, isn't a symbolic link and, once `VELORAUG_MEDIA_ROOT_MARKER` is set, holds a marker file, which can carry the volume UUID.
- While anything is wrong, the worker claims, publishes and removes nothing, and logs `worker.storage_unavailable`.

**A10-4 · High · The host storage guard isn't in version control**

> **Fixed on 30 Nov 2026,** on branch `infra/storage-guard`: [`infra/storage/`](../../infra/storage) holds byte-for-byte copies of the guard, its drop-in and the fstab lines, plus `install.sh` to rebuild a host and to `--verify` one.

`veloraug-storage-check` and its systemd override exist only on the server. A rebuilt host would lose them, and no one can review them. Remediation: add both to `infra/`, plus the marker-file creation, in Stage A of the rollout.

**A10-5 · Medium · An unexpected exception restarts the worker**

`run_forever` caught only `DatabaseUnavailable`. Any other exception ended the process; Docker restarted it, and `recover()` reset the work. Fixed: `Worker.cycle()` logs the error, emits `worker.cycle_failed` and waits with a growing back-off (capped at 300 s). Inside one original, `process()` turns an unforeseen error into a counted, bounded retry.

**A10-6 · Medium · `rmtree(..., ignore_errors=True)` in `Publisher.remove` defeats its own safety rule**

The comment says local files go before the state becomes `removed`, so a failure keeps the original `removing`. But `ignore_errors=True` meant an output folder that couldn't be deleted was ignored, and the row was marked `removed` anyway, leaving files that nothing would ever find. Fixed: `remove_tree(strict=True)` raises. It also never deletes through a symbolic link.

### 14.4 Answers to the brief's fifteen questions

| # | Question | Answer, from the code at `0817fd2` |
| --- | --- | --- |
| 1 | Why did about 177 GiB build up in uploads? | Arrival was twice conversion speed, sources wait only on the VPS, admission doesn't check disk, and publishing and removal were starved (§5, A01-1, A02-2, A04-1) |
| 2 | Are originals kept after completion? | No. `Publisher.publish` deletes the source after commit (A02-1). They're kept for `failed` originals, indefinitely (A06-1) |
| 3 | Does published HLS stay on disk? | No, except after a crash between commit and delete (A02-4). Since Milestone 1, `local_cleaned_at` stays unset in that case, and `media_ops report` lists it |
| 4 | Do incomplete tusd uploads accumulate? | Yes. No expiry exists (A05-1) |
| 5 | Do failed conversions leave orphan output? | Mostly no: output is deleted on failure. A failed publish keeps both source and output (A06-1). The `rmtree` in `remove()` could leave output behind (A10-6) |
| 6 | Are interrupted jobs recovered safely? | Only with exactly one worker, and only at start-up (A06-2). Since Milestone 1: leases, a heartbeat, and periodic recovery of expired leases |
| 7 | Can repeated failures terminate the worker? | Yes, any exception other than `DatabaseUnavailable` (A10-5). Fixed |
| 8 | Does upload admission check free storage? | No (A04-1). Still open: Milestone 3 |
| 9 | Can concurrent uploads overcommit disk? | Yes (A04-1, A04-3). Still open: Milestone 3 |
| 10 | Does R2 publishing verify every object? | Size by `HEAD` only, for every uploaded object. No content checksum, and no check that the playlists and the R2 listing agree (A02-3). Still open: Milestone 2 |
| 11 | Can local files go before the DB commit? | No. Deletion follows the commit in `publish()` |
| 12 | Can cleanup delete active media? | The only deletions are by DB state, of `<root>/<uuid>`. A10-1 was the real risk. No age- or size-based deletion exists |
| 13 | Do queued jobs reference local or remote originals? | Local only: `upload_dir / str(id)` (A03-1) |
| 14 | Does the worker identify the media filesystem? | No (A10-3). Fixed by the marker check, which is off until the marker is created and the setting is turned on |
| 15 | Do movies and episodes share one lifecycle? | Yes. An episode is an item with its own original. There's no separate storage path |
