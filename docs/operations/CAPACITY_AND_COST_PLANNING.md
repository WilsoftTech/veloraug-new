# Capacity and cost planning

How far the current server and storage go as the library grows, what it costs, and when to change something.

Every number below is marked as one of:
- **[measured]**, from production, with its source;
- **[assumed]**, a planning figure;
- **[price]**, a published list price, checked on the date given. Prices change: check the live pages before committing money.

Dated 29 November 2026; conversion and publishing figures updated 30 November 2026 from [FFMPEG_BENCHMARKS.md](FFMPEG_BENCHMARKS.md).

## 1. What a film costs to keep and to make

| Quantity | Value | Basis |
| --- | --- | --- |
| Original's bitrate | ≈1.0 GB per hour of film (281 kB/s) | [measured] over 126 ready originals, audit §9 |
| Average film | 80 min, 1.35 GB original | [measured] audit §9 |
| Original sizes | p90 2.05 GB, largest 3.77 GB, queue average 0.92 GB | [measured] audit §4 and §7 |
| Streamed HLS | 1.34× the original | [measured] audit §9 |
| `download.mp4` files | about the same as HLS again | [measured] audit §9. Downloads are kept in every quality, by the owner's choice |
| **Kept in R2 per film** | **≈2.7× the original ≈ 3.6 GB per average film** | [measured] |
| R2 objects per film | ≈1,400 (one publish: 1,366 objects) | [measured] worker log, audit §7 |
| Conversion speed | Median 0.77 s per second of film for a 1080p source with 3 qualities (18 films); 0.49 with 2 qualities (22); 0.25 for a 720p source (10). 3 cores, `veryfast` | [measured] production worker log, 50 films, 28–30 Nov 2026 |
| Publishing | Median 7.4 min per film (937 objects), p90 14.7 min: ≈384 ms per object, one at a time. PR #41 sends 8 at once | [measured] same 50 films. Not yet measured with #41 |
| Films ready per day | 1.27 per hour over 48 h, about 30 a day; 13–30 on bulk days. 29.4 a day over 28–30 Nov, with the worker converting 57% of the time, publishing 18% and waiting the rest | [measured] audit A07-1; worker log |
| End to end | Median 0.66 s per second of film: 31.5 min for a 45-minute episode, 53 min for an average 80-minute film | [measured] same 50 films |
| Converter resources | about 3 cores at 298–340% CPU; 480–549 MiB RAM | [measured] audit §7 and the brief |
| Peak local workspace per film | 3.0–4.1× its source: ≈5.5 GB average, ≈8.4 GB p90, ≈15.5 GB largest | [measured] audit §9 |
| **Planning throughput, one worker** | **24 films a day** (about 32 GB of originals) | [assumed] 80-minute films at the measured 0.66 s per second would give 27 a day with no idle time; 24 keeps a margin |

The bottleneck is CPU for x264 on 3 of the host's 4 cores, then publishing. RAM and disk I/O aren't limits (audit A07-1). The Phase 7 benchmarks ([FFMPEG_BENCHMARKS.md](FFMPEG_BENCHMARKS.md)) found that `veryfast` remains the right preset, and that two changes could raise throughput: parallel uploads (PR #41) and limiting x264 to 3 threads (21% faster on x86, not yet checked on ARM). Together they might take a 45-minute episode from 31.5 to about 20 minutes: an estimate, not a measurement.

## 2. Prices used

| Item | Price | Source |
| --- | --- | --- |
| R2 Standard storage | $0.015 per GB-month, first 10 GB-month free | [price] Cloudflare R2 pricing, 29 Nov 2026 |
| R2 Infrequent Access | $0.01 per GB-month, $0.01 per GB to read back, 30-day minimum, no free tier | [price] same |
| R2 Class A (writes, listing) | $4.50 per million, first 1 million a month free (Standard) | [price] same |
| R2 Class B (reads) | $0.36 per million, first 10 million a month free (Standard) | [price] same |
| R2 egress | free | [price] same |
| OCI block storage, beyond the free 200 GB | ≈$0.0425 per GB-month at Balanced performance: ≈$0.0255 storage plus ≈$0.017 for the 10 VPU/GB performance level | [price] the VPU part is from Oracle's price list; the $0.0255 storage figure is from an older Oracle document and **wasn't confirmed** on the live list. Check it |
| OCI Always Free block storage | 200 GB in total, across all boot and block volumes in the tenancy | [price] Oracle Always Free docs |
| OCI A1 compute beyond the free allowance | ≈$0.01 per OCPU-hour and ≈$0.0015 per GB-hour | [assumed] from memory, **not checked**: confirm on Oracle's price list |

### What production probably costs now

The 193 GiB boot volume plus the 500 GB media volume is about 700 GB, against 200 GB free. About 500 GB is therefore billed, at roughly **$21 a month** [assumed, from the price above]. A user report suggests OCI may bill a volume in full once the free total is passed. Check the actual invoice: this is decision 1 in section 6.

R2 for the current library is about 0.45 TB, or about **$7 a month** [measured from `media_renditions`, audit A03-2; the bucket wasn't listed].

## 3. Capacity by library size

These assume the measured mix in section 1, one worker at 24 films a day, R2 Standard, and that the library grows by uploads.

| Library | R2 kept (HLS + downloads) | R2 a month | One-off writes to publish | Time to convert it all, one worker | Originals if also kept in R2 (section 5) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 100 films | 0.36 TB | $5 | 0.14 M ops: free | 4 days | 0.14 TB: $2 a month |
| 500 | 1.8 TB | $27 | 0.7 M: free | 21 days | 0.68 TB: $10 |
| 1,000 | 3.6 TB | $54 | 1.4 M: ≈$2 | 6 weeks | 1.35 TB: $20 |
| 5,000 | 18 TB | $270 | 7 M: ≈$27 | 7 months | 6.8 TB: $101 |
| 10,000 | 36 TB | $540 | 14 M: ≈$59 | 14 months | 13.5 TB: $203 |

The write costs assume a whole library published within one month. At one worker's pace, about 720 films (1 million writes) a month are published, so the free allowance covers most of it.

Series episodes follow the same per-hour figures. A 45-minute episode is about 2.0 GB in R2, with about 3 GB of peak workspace.

**Playback reads** are Class B operations, about one per 6-second chunk: about 600 per hour watched, plus playlists [assumed]. 10,000 hours watched a month is about 6 million reads, inside the free 10 million. 100,000 hours is about 60 million, roughly **$18 a month**. Egress is free. These are upper bounds, since Cloudflare's cache in front of R2 serves some reads.

## 4. The server's limits

### Local disk

The media volume has 492 GiB usable [measured].

**Today, with queued originals kept on the server:**
- Upload admission keeps a 100 GiB reserve.
- One worst-case conversion needs about 16 GiB.
- That leaves about **376 GiB (404 GB), or about 300 average films**, of queue. The disk only empties at the conversion rate.

**Sustainable upload rate:** about 24 films, or 32 GB, a day [assumed]. Faster than that, the queue grows by the difference. Bulk days of 46–89 films [measured, audit §5] fill a 300-film buffer in about 5–14 days. Upload admission (Stage C) then refuses new uploads, rather than letting the disk fill. Waiting films keep converting either way.

**With originals in R2 (section 5):** local disk is only in-flight work, about 20 GB per worker, whatever the queue's length.

### CPU

One worker gives about 24 films a day [assumed]. Two conversions at once on the same 3 cores gave 20–26% more throughput in the benchmarks, but probably for the same reason as the thread limit: x264 starts more threads than 3 cores can use. Try the thread limit first; it costs no memory or workspace (FFMPEG_BENCHMARKS.md). Leases from Milestone 1 make a second worker *machine* safe.

### RAM

Not a limit. A conversion uses about 0.5 GiB of the host's 24 GiB [measured].

## 5. Originals: deleted once published (decided)

**Decided by the owner, 29 November 2026: originals are deleted once published**, as the worker already does. So the "originals if also kept in R2" column of section 3 doesn't apply, and costs nothing. The options weighed are kept below for the record.

Today an original is deleted once its film is published. The owner keeps their own copy, which nobody has verified (audit A02-5). Keeping originals in R2 would allow a film to be converted again without a new upload. It is also what Phase 3 needs, to move the queue off the server's disk.

| Option | Cost at 1,000 films | Gains | Risk |
| --- | --- | --- | --- |
| Delete once published (today) | $0 | | Re-converting needs a new upload. Unpublished uploads are on one disk with no backup |
| Keep in R2 Standard | ≈$20 a month | Re-convert any time. The queue lives off-server | |
| Keep in R2 Infrequent Access | ≈$13.5 a month, plus $0.01 per GB read back | The same, cheaper while unread | 30-day minimum charge |
| Keep for N days, then delete | ≈$0.02 a month for each film kept | Covers the period when problems show up | |

With originals deleted once published, Stages G and H of [the rollout](PRODUCTION_ROLLOUT.md) aren't planned. Two consequences follow:
- Converting a film again, such as for a new quality, needs a new upload from the owner's copy.
- Queued uploads still exist only on the media volume until published (section 7).

## 6. When to upgrade

| Resource | Change when | First choice | Cost |
| --- | --- | --- | --- |
| **Media disk** | The dashboard trend stays above 70% between bulk uploads, or admission refuses uploads for days | Hold only *queued* originals in R2 until published, still deleting them then (Phase 3, not planned), instead of growing the volume: R2 is about a third of block storage's price per GB | about $0.015 per GB-month, against about $0.0425. For example, about $10 a month for a 500-film queue |
| **CPU, conversion** | The oldest waiting film is over 48 h for a week, or arrivals stay above about 24 films a day | First run the Phase 7 benchmarks: a faster preset (`superfast`) may gain 20–30%, with an approved quality check. Then a second worker machine | A paid OCI A1 machine of 4 OCPU / 24 GB is roughly $55 a month [assumed]. Smaller ones cost less |
| **RAM** | Not foreseen | | |
| **R2** | No limit to plan for. Consider Infrequent Access only for originals, if kept | | Section 3 |
| **Dedicated transcoding** | Sustained over about 50 films a day, or a backlog over a month | Two or more workers, which needs originals in R2 so any worker can fetch them | Per worker, as above |

## 7. Recovery and backup

The procedures are in [MEDIA_BACKUP_AND_RECOVERY.md](MEDIA_BACKUP_AND_RECOVERY.md).

| What | Where | If lost |
| --- | --- | --- |
| Published films | R2 | R2 keeps its own redundancy. No second copy exists |
| Unpublished uploads | The media volume only, no backup | **Lost**: they must be uploaded again. This is the main gap |
| Database | Neon, with point-in-time restore and backup branches | Restore a branch: see [the rollout](PRODUCTION_ROLLOUT.md) |
| Server settings | `/opt/veloraug/env` | Recreate them from the owner's records |

To close the gap for unpublished uploads, either keep queued originals in R2 (Phase 3), or take OCI block volume backups of the media volume. Always Free includes 5 volume backups, but their storage may be billed: check before relying on them.

## 8. What would make these numbers better

1. ~~Run the Phase 7 FFmpeg benchmarks.~~ Done 30 Nov 2026: [FFMPEG_BENCHMARKS.md](FFMPEG_BENCHMARKS.md). Still to measure: `-threads 3` on the ARM host, and publish times on production after #41.
2. **Count the R2 bucket's objects and bytes** once, to replace the 0.45 TB estimate. `python -m app.media_reconcile` prints both, and the share that is published films ([runbook §9](MEDIA_STORAGE_RUNBOOK.md)).
3. **Read the OCI invoice** for block storage, to replace section 2's figure.
4. **After a month of Milestone 6,** take the real trend from `media_capacity_history`, and arrivals and completions from `media_original_events`.
