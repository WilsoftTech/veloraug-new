# Staging recovery tests

Remediation plan Phase 8: load, kill and recovery tests. They run on a **local stand-in for production**, on one computer with Docker, free of charge. Nothing touches the server, Neon or R2.

Dated 1 December 2026. Raw results: [benchmarks/staging-recovery.jsonl](benchmarks/staging-recovery.jsonl), one JSON line per scenario run.

## What the stand-in is

[infra/staging/compose.yaml](../../infra/staging/compose.yaml) runs the media pipeline with production's images, users, lockdown and tusd flags:
- `media-hooks`;
- `tusd-storage`;
- `media-converter`;
- `media-worker`.

What differs from production:

| Production | Stand-in | Why |
| --- | --- | --- |
| Neon | Postgres 17 in a container, set up as Neon is (`tests/db_support.py`), all migrations to 0026 | Free, and can be stopped at will |
| R2 | VersityGW, an S3-compatible store, pinned by digest | Free. Checked first with the publisher's own `R2Store`: single and multipart uploads with SHA-256 checksums, MD5 ETags, ranged reads, listing, deletion |
| Worker started by `python -m app.media_worker` | The same, through [entry.py](../../infra/staging/entry.py), which runs it as `__main__` exactly as `-m` does | The app accepts only an R2 address. `entry.py` swaps in the local store's settings, here only |
| Lease 300 s, retries from 60 s, poll 10 s | Lease 60 s, retries from 5 s, poll 2 s | A kill test then takes minutes, not hours |
| The media volume, 500 GB | Docker volumes on this computer's disk | A full disk is acted out by raising the reserves (below), not by filling a disk |
| Films of 20–60 min | 17 generated films, 40–104 s, 480p and 720p | Docker here has 2.8 GB of memory and 4 CPUs |

**Run it** from the repository root, with Docker running:

```bash
services/api/.venv/bin/python infra/staging/run.py                 # all 16, about 30 min
services/api/.venv/bin/python infra/staging/run.py --only host_reboot
services/api/.venv/bin/python infra/staging/run.py --keep          # leave it running after
```

It builds everything from scratch and tears it down after, volumes included. Ports are on 127.0.0.1 only. The passwords in the compose file are local placeholders, not secrets.

**Every scenario ends with the same checks:**
- every published film is whole in the store (`app.media_reconcile`: every playlist, chunk and download file present and non-empty);
- nothing is left on the media volume that shouldn't be (`app.media_ops report`: no orphan, leftover, stale workspace or expired upload);
- nothing is stuck mid-stage;
- no duplicate qualities.

Some scenarios also download a published film and decode all of it with FFmpeg: its stream and every download file.

## Results

Final run, 1 December 2026, from this branch's working tree before its commit: **16 of 16 scenarios pass.** `host_reboot` failed twice first, both times in the test client, not the pipeline: its first request after the restart was dropped by Docker Desktop's port forwarding. The client now waits for tusd to answer first. All three runs are in the results file.

| Scenario | What happens | Result |
| --- | --- | --- |
| `baseline` | Upload → convert → publish | Ready in 18 s; plays |
| `kill_tusd_mid_upload` | tusd SIGKILLed halfway through an upload | The client resumed from 12.6 of 17 MB; ready, 0 attempts |
| `hook_missed` | The hook listener is down when an upload finishes | The worker found the complete file itself; ready |
| `kill_worker_converting` | Worker SIGKILLed at 10%; Docker restarts the same container | Took its own lease back at once; ready 23 s after the kill, 0 attempts |
| `kill_worker_converting_replaced` | The same, but a new container replaces it, as a deploy does | Waited out the 60 s lease, then converted; ready after 102 s |
| `kill_converter_converting` | The converter SIGKILLed mid-film | Retried as `converter_unavailable`; ready after 48 s. **Before the fix below, recorded as `worker_io`, "an unexpected error"** |
| `kill_worker_publishing` | Worker SIGKILLed while a file was being sent; replaced | The new worker waited for the lease and published it whole; ready after 57 s; plays |
| `stop_worker_gracefully` | `docker stop`, as a deploy does (#44) | Mid-conversion: stopped in 3.4 s, handed back as `received`, 0 attempts. Mid-publish: stopped in 4.9 s, once the file under way finished; handed back as `publishing`, ready 5 s after restart |
| `storage_outage_while_publishing` | The store is down for 40 s as the publish starts | One failed attempt with back-off, then ready; plays |
| `storage_outage_gives_up` | The store stays down | Failed after 6 attempts as `publish_failed`, never half-ready, with its upload and converted files kept. After `ops requeue-failed`: ready |
| `database_outage_converting` | Postgres stopped for 30 s mid-conversion | Ready, 0 attempts |
| `database_outage_publishing` | Postgres stopped while the files are sent, so the final commit can't happen | Files sent, commit failed, retried once Postgres was back; ready; plays |
| `host_reboot` | Everything SIGKILLed at once, mid-upload and mid-conversion; then started again | The upload resumed; both films ready, 0 attempts |
| `burst_refusal` | 46 uploads of 100 MB at once, declaring 3× the 1.5 GB headroom, admission enforcing | **Exactly the 11 predicted were admitted**; 35 refused with 507 and "storage is nearly full… Try again later"; all 35 refused keys left unspent |
| `disk_emergency` | Conversion reserve set above the free space, and alert thresholds lowered | The new film waited in `received`, uncounted, while the converted one still published; the alert fired: `FIRING [critical] Media disk 6% used`; with the reserve restored, it converted |
| `bulk` | 12 films over 3 parallel uploads | All ready, 0 attempts, no upload errors; 343 s in all |

After every passing scenario the checks found no problem: published films whole, nothing left behind, nothing stuck.

## Found and fixed

**F1. The worker never caught the converter's errors by their type.** This had been the case in production since the converter was split out.
- **Why:** `python -m app.media_worker` runs the worker as `__main__`, and the converter client imports `app.media_worker` again. That gives two copies of every class in it, so the worker's `except ConversionFailed` was one copy and what the converter client raised was the other's.
- **What it caused:**
  - A converter restart was recorded as "An unexpected error stopped the conversion (ConverterUnavailable)", code `worker_io`.
  - The disk filling mid-conversion counted as a failed attempt: after 4 the film would be failed. The code means to defer it, uncounted.
  - A timeout or a stalled FFmpeg was retried rather than failed.
- **Why the tests missed it:** they import the module normally, so they never see the second copy. The staging run showed it on the first converter kill.
- **The fix:** `media_worker`'s `__main__` block runs the imported copy's `main()`. `test_run_as_a_module_the_worker_has_one_copy_of_its_classes` fails without it.

**F2. `ops report --json` always crashed.** Postgres's `sum()` of a `bigint` is `numeric`, and `json.dumps` refused the `Decimal`. The query now casts it to `bigint`. `test_the_storage_report_can_be_read_as_json` fails without the fix.

## What this doesn't show

The plan asks for some things this stand-in can't do. They are listed here rather than claimed.

- **Real R2 and Neon.** The store and database are stand-ins. R2's own behaviour was checked separately by `scripts/check_r2.py` (9/9 on `veloraug-dev`). Neon's network failures are acted out by stopping Postgres, which fails fast; a slow or half-open network isn't tested.
- **Production's scale and hardware.** The films are 40–104 s and the computer is an x86 PC, not the ARM server. The bulk run's 126 films an hour is the pipeline's overhead on small films, **not capacity**. Capacity is in [FFMPEG_BENCHMARKS.md](FFMPEG_BENCHMARKS.md): about 23 min to convert and 7 to publish a 45-minute episode on the server.
- **100 films and 24 hours.** The bulk run is 12 films over 6 minutes, scaled to this computer's Docker.
- **A real host reboot or cloudflared.** "Reboot" is every container SIGKILLed at once. The tunnel and the upload proxy (`app.upload_proxy`) aren't in the stand-in: the client talks to tusd directly, as the proxy does.
- **A really full disk.** Filling a disk was acted out with the reserve settings; the volume guard's response to a missing mount is unit-tested (scenario 21 in [MEDIA_TEST_COVERAGE.md](../audits/MEDIA_TEST_COVERAGE.md)).
- **The R2 alert.** It wasn't seen during the 40 s store outage: alerts are checked once a minute, so an outage that short can fall between checks. The rule is unit-tested.
- **Players.** Decoding every file with FFmpeg is the nearest the stand-in gets; web and Android players were last checked by hand.
