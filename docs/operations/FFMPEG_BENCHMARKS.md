# FFmpeg conversion benchmarks

Measurements of the media worker's conversion on the owner's VJ films: which x264 preset to use, how many threads, whether to run two conversions at once, and how long publishing takes. This is brief Phase 7. Capacity figures built on it are in [CAPACITY_AND_COST_PLANNING.md](CAPACITY_AND_COST_PLANNING.md).

Dated 30 November 2026.

## Summary

| Question | Answer |
| --- | --- |
| Change the preset from `veryfast`? | **No.** `superfast` is 32–36% faster but makes files 32% larger (47% larger at 360p) with no better picture. `faster` looks slightly better but is 28–39% slower and 11% larger |
| Limit x264 to 3 threads? | **Probably yes, after one check on ARM.** It cut conversion time by 21% here, with the same files and less memory. It is untested on the production processor |
| Two conversions at once? | **Not yet.** They gave 20–26% more throughput here, but probably for the same reason as the thread limit. Test them only after the thread limit |
| Upload chunks in parallel? | **Yes,** done in PR #41. Publishing is a quarter of each film's time on production, and 8 uploads at once were 6.7× faster in a test |
| Do the outputs play everywhere? | They are unchanged: H.264 High, levels 2.1–4.0, every chunk on a keyframe and aligned across qualities. That held for all 211 conversions, the whole film included |

No setting has been changed. Each change above needs the owner's approval, and the preset change isn't recommended.

## Method

`services/api/scripts/bench_conversion.py` runs inside the worker's own image, `veloraug-media-worker`, with FFmpeg 7.1.5. It uses the worker's own probe, ladder, FFmpeg command and download step, so only the setting under test changes.

- **Films:** 10 of the owner's films from the local library, read-only. They were picked to cover what was found when probing 228 of them:
  - 1080p and 1920×800;
  - 24, 25, 30 and 48 fps;
  - two HEVC 10-bit films;
  - 720p sources and one 720×406 source;
  - bitrates from 0.96 to 4.62 Mbit/s;
  - ladders of 1 to 4 qualities.
- **Excerpts:** each film's ladder is worked out from the whole film, as the worker does it. Then three one-minute excerpts are converted, cut at ¼, ½ and ¾ of the film. That gives 30 excerpts, about 30 minutes of film, per setting.
- **Measured per conversion:**
  - wall-clock time, and its ratio to the film's length, given as seconds per second of film;
  - frames per second, CPU time and use, peak memory;
  - output size per quality, and the time to join the download files;
  - H.264 profile and level;
  - whether every chunk starts on a keyframe, at the same moment in every quality.
- **Quality:** each quality is compared with the original, scaled to the same size, using SSIM and PSNR. The FFmpeg in the image has no VMAF. Both videos are put on the source's frame grid. Up to ±3 frames of offset are tried over the first 15 s, and the best offset is used for the whole minute. The chosen offsets were 0–3 frames and steady within each film.
- **Limits:** 3 CPUs, as the production converter has. The production converter has 4 GB of memory; here it was 2.5 GB, which nothing came close to.

The raw results are in [`benchmarks/2026-11-30-conversion.jsonl`](benchmarks/2026-11-30-conversion.jsonl), one row per conversion.
- Quality figures come from the rows with `"kind": "rescore"`.
- The first run's quality scores were wrong and have been removed. They paired frames by order, and a quality can have 2–6 frames more than its source.
- The row for `veryfast` excerpt `f04c1` in the first run is left out of the timings, because its container was paused partway through.

### The hardware caveat

The benchmarks ran on an Intel i5-4590, an x86 processor with 4 cores. Production is an OCI A1 machine: 4 ARM Neoverse-N1 cores.

- **Absolute times** will differ between the two. Even so, they turned out close: this whole 3-quality film took 0.71 s per second of film, and production's 3-quality films took a median of 0.77.
- **Ratios between settings** usually carry over between processors for x264, but that isn't certain. The thread limit especially should be checked on ARM before relying on it.

### Noise between runs

The same 30 `veryfast` excerpts took 0.648 s per second of film in the first run and 0.720 in the second, 11% apart. The PC was in use for other work. So each comparison below is between settings in the **same** run, and both runs are shown.

## Presets

30 excerpts from 10 films. Time is seconds of work per second of film, so lower is faster.

| | `veryfast` (now) | `superfast` | `faster` |
| --- | --- | --- | --- |
| Time, run 1 | 0.648 | 0.417 | 0.827 |
| Time, run 2 | 0.720 | 0.491 | 1.002 |
| **Time against `veryfast`** | 1 | **0.64–0.68** | **1.28–1.39** |
| Frames per second, median | 34 | 56 | 25 |
| **Size against `veryfast`** | 1 | **1.32** | **1.11** |
| SSIM 1080p, mean | 0.9869 | 0.9859 | 0.9880 |
| SSIM 360p, mean | 0.9795 | 0.9805 | 0.9820 |
| PSNR 1080p, mean | 45.0 dB | 44.8 dB | 45.8 dB |
| Worst SSIM, any quality | 0.955 | 0.944 | 0.960 |
| Peak memory, largest | 722 MiB | 639 MiB | 843 MiB |
| CPU | 297% | 297% | 297% |

For context, SSIM above about 0.98 is generally hard to tell from the source when watching normally. All three presets are there on average. The lowest scores are in one high-motion excerpt of the 48 fps film at 360p.

### Quality and size per quality, against `veryfast`

| Quality | Excerpts | `superfast` SSIM | `superfast` PSNR | `superfast` size | `faster` SSIM | `faster` PSNR | `faster` size |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 360p | 30 | +0.0009 | +0.6 dB | ×1.47 | +0.0025 | +0.9 dB | ×1.10 |
| 480p | 6 | −0.0003 | +0.1 dB | ×1.39 | +0.0019 | +0.7 dB | ×1.13 |
| 720p | 21 | −0.0003 | 0.0 dB | ×1.40 | +0.0016 | +0.8 dB | ×1.14 |
| 1080p | 21 | −0.0010 | −0.3 dB | ×1.32 | +0.0011 | +0.8 dB | ×1.13 |

Average bitrate with `veryfast`: 0.51 Mbit/s at 360p, 0.99 at 480p, 1.37 at 720p and 2.11 at 1080p. With `superfast` they are 0.70, 1.29, 1.83 and 2.74.

**What this means.**
- **`superfast` saves conversion time by spending bytes.** The picture is the same; the files are a third bigger. Every view of a film then uses that much more data, and the most at 360p (+47%), the quality viewers on phone data are most likely to watch. Storage and the `download.mp4` copies grow by a third too: about $0.017 more per average film per month at R2's price.
- **`faster` buys a small quality gain,** under 1 dB, for 11% more data and about a third more conversion time.
- **`veryfast` is the right balance.** Keep it.

### Per film

Run 2. Time in seconds per second of film; size against `veryfast`; SSIM and PSNR at each film's top quality.

| Film | Source | Qualities | `veryfast` | `superfast` | `faster` |
| --- | --- | --- | --- | --- | --- |
| 1 | H.264 1920×800, 24 fps, 2.69 Mbit/s | 360/720/1080 | 0.86 · 0.9820 / 43.0 | 0.54 · ×1.29 · 0.9801 / 42.5 | 1.15 · ×1.11 · 0.9838 / 43.8 |
| 2 | H.264 1920×804, 29.97 fps, 2.75 | 360/720/1080 | 0.82 · 0.9887 / 44.8 | 0.57 · ×1.44 · 0.9887 / 45.0 | 1.10 · ×1.16 · 0.9903 / 45.8 |
| 3 | H.264 1080p, 23.98 fps, 3.45 | 360/720/1080 | 1.24 · 0.9865 / 44.8 | 0.98 · ×1.25 · 0.9859 / 44.8 | 1.43 · ×1.10 · 0.9876 / 45.6 |
| 4 | H.264 1080p, 47.95 fps, 4.62 | 360/480/720/1080 | 1.10 · 0.9891 / 45.2 | 0.78 · ×1.32 · 0.9880 / 44.8 | 1.96 · ×1.10 · 0.9909 / 46.4 |
| 5 | HEVC 10-bit 1080p, 24 fps, 2.56 | 360/720/1080 | 0.92 · 0.9868 / 44.3 | 0.58 · ×1.46 · 0.9861 / 43.9 | 1.09 · ×1.11 · 0.9878 / 44.9 |
| 6 | HEVC 10-bit 1920×800, 23.98 fps, 1.71 | 360/1080 | 0.76 · 0.9837 / 45.1 | 0.44 · ×1.20 · 0.9824 / 44.9 | 0.94 · ×1.12 · 0.9839 / 45.6 |
| 7 | H.264 1080p, 23.98 fps, 1.13 | 360/1080 | 0.61 · 0.9912 / 48.1 | 0.37 · ×1.27 · 0.9899 / 47.6 | 0.73 · ×1.09 · 0.9916 / 48.7 |
| 8 | H.264 720p, 25 fps, 0.96 | 360/720 | 0.24 · 0.9895 / 45.7 | 0.20 · ×1.34 · 0.9883 / 45.3 | 0.46 · ×1.14 · 0.9908 / 46.7 |
| 9 | H.264 720p, 23.98 fps, 2.5 | 360/480/720 | 0.46 · 0.9889 / 45.2 | 0.35 · ×1.32 · 0.9887 / 45.2 | 0.93 · ×1.12 · 0.9900 / 45.9 |
| 10 | H.264 720×406, 29.97 fps, 1.08 | 360 | 0.14 · 0.9844 / 42.1 | 0.06 · ×1.38 · 0.9854 / 42.8 | 0.14 · ×1.09 · 0.9863 / 43.0 |

Things these rows show:
- **The ladder sets the time more than the resolution of the source does.** A 1080p source with two qualities (film 7) converts in half the time of one with three (film 3). Production's logs show the same thing.
- **The worker doesn't upscale.** The 720×406 film gets only 360p (638×360). The 720p films stop at 720p. No quality is taller than its source, as the brief asks.
- **The two HEVC 10-bit films convert as fast as H.264 ones** and score the same. Decoding them isn't a bottleneck.

## Threads

x264 picks its own thread count from the cores it sees. In the container that is 4 cores, while Docker allows it only 3. One conversion runs 2–4 encoders, one per quality, each with its own threads. Adding `-threads 3` to the worker's command, all else unchanged:

| | Default threads | `-threads 3` |
| --- | --- | --- |
| Time, 29 excerpts, run 1 | 0.648 | **0.514 (−21%)** |
| Per film, against default | | 0.65–0.94: **faster for every film** |
| Size | | +0.15% |
| Peak memory, largest | 722 MiB | 615 MiB |
| CPU | 297% | 298% |

The CPU was fully used either way. The likely explanation is that too many threads competing for 3 cores waste time switching. The threads run came last in run 1, and later runs were slower, not faster, so the gain isn't drift.

## Two conversions at once

Three pairs of excerpts, `veryfast`, run 1, against the same two converted one after the other:

| Pair | One after the other | Both at once | Ratio | Peak memory, each |
| --- | --- | --- | --- | --- |
| Films 1 + 2 | 107 s | 79 s | 0.74 | 519 / 516 MiB |
| Films 3 + 4 | 170 s | 132 s | 0.78 | 648 / 707 MiB |
| Films 5 + 6 | 90 s | 72 s | 0.80 | 698 / 442 MiB |

Two at once gave 20–26% more throughput. That contradicts the capacity plan's assumption that a second conversion would add nothing. But the gain is similar in size to the thread limit's, and probably has the same cause. The two weren't tested together.

Running two at once also costs things the thread limit doesn't:
- twice the memory;
- twice the conversion workspace on the media volume;
- two films half-done at any moment.

## A whole film

One 88-minute film, film 1, converted whole with `veryfast` to check the excerpts:

| | Result |
| --- | --- |
| Conversion | 63 min: 0.714 s per second of film, 33.6 fps |
| Joining the download files | 107 s |
| CPU, peak memory | 298%, 569 MiB |
| HLS, `download.mp4` | 2.72 GB each |
| Chunks | 884; each starts on a keyframe, and the lengths match across every quality |

The excerpts of the same film took 0.79 (run 1) and 0.86 (run 2). **The excerpts overstate a whole film's time by 10–20%,** probably because each excerpt starts cold. Use them to compare settings, not to predict a film's time.

## Production, for comparison

From the production worker's logs: the last 50 films, 28 Nov 16:04 to 30 Nov 08:52 (40.8 h). Read only; nothing was run on the server. All 50 were H.264 with mp3 audio, mostly episodes of about 45 minutes.

| | Median | Notes |
| --- | --- | --- |
| Conversion, 1080p source, 2 qualities | 0.49 s per second of film | 22 films |
| Conversion, 1080p source, 3 qualities | 0.77 | 18 films |
| Conversion, 720p source | 0.25 | 10 films |
| Conversion per film | 23 min | 45-minute episode |
| **Publishing per film** | **7.4 min** | 937 objects; p90 14.7 min, largest 27.6 min; ≈384 ms per object |
| End to end per film | 31.5 min | 0.66 s per second of film |

Over the 40.8 hours, the worker spent 57% of its time converting and 18% publishing; the rest it waited for uploads. It finished 29.4 films a day.

## Publishing

Publishing sent one file at a time. From the same home connection, uploading 120 files of 1 MB to the development bucket took:

| Uploads at once | Time |
| --- | --- |
| 1 | 168 s |
| 8 | 25 s |
| 16 | 16 s |

PR #41 sends a film's chunks 8 at a time (`VELORAUG_MEDIA_UPLOAD_WORKERS`). Large files still go one at a time, and playlists go after the chunks. The server's connection to R2 differs from a home one, so measure the new publish time from production's logs after #41 is deployed.

## What it could add up to

An **estimate,** not a measurement: what each change might do to a 45-minute episode on production.

| | Conversion | Publishing | Per film | Films a day if never idle |
| --- | --- | --- | --- | --- |
| Now | 23 min | 7.4 min | 31.5 min | ≈45 |
| With #41 | 23 min | ≈1–2 min | ≈25 min | ≈57 |
| With #41 and `-threads 3` | ≈18 min | ≈1–2 min | ≈20 min | ≈72 |

Both figures for the changes rest on assumptions:
- the publish time assumes the home test's gain carries to the server;
- the conversion time assumes the thread gain carries to ARM.

## Recommendations

1. **Keep `-preset veryfast`.** Changing it trades either data and storage (`superfast`) or time (`faster`) for little in return. Either change would need the owner's approval.
2. **Merge and deploy #41,** then read the new publish times from the worker's logs.
3. **Check `-threads 3` on ARM, then make it a setting.**
   - The check: run `bench_conversion.py` with `--variants veryfast,veryfast-threads3` on an ARM machine. Production's host is the only one, so this means running there while the worker's queue is empty. That needs approval, and must stop if an upload arrives.
   - If the gain holds, add a worker setting for x264's threads. Its default would leave the command as it is now. Turning it on needs approval.
4. **Leave two conversions at once until after step 3.** Then measure the two together, with the memory and workspace costs above.
5. **Check playback on real devices** before any change that alters the output (a preset or the thread count). This benchmark checked the format, not the players.

## Running it again

From `services/api` in a checkout, with the worker's image built:

```bash
docker volume create veloraug-bench
docker run --rm --user root --cpus 3 --memory 4g \
  -v <films folder>:/films:ro -v veloraug-bench:/bench \
  -v "$PWD/scripts:/checks:ro" -v <results folder>:/results \
  --entrypoint python veloraug-media-worker:<tag> \
  /checks/bench_conversion.py /results/films.txt /results/results.jsonl \
  --variants veryfast,superfast,faster --clips 3 --seconds 60
```

- `films.txt` lists one film per line, relative to the films folder.
- Add `--parallel 2` for the two-at-once test.
- Add `--full <n>` to convert film *n* whole, without quality scoring.
- A stopped run carries on where it left off.
- The run above took about 3 hours here.
- Never point it at the production media volume. It needs only read access to the films, and it writes only to its own volume.
