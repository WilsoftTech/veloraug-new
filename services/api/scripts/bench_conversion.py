"""Benchmarks the worker's FFmpeg conversion on real films. Read-only on them.

Runs inside the media worker's image, with the worker's own probe, ladder,
FFmpeg command and download step. Only the setting under test changes: the
x264 preset, x264's threads, or how many conversions run at once. Each film's
ladder is worked out from the whole film, as the worker does, and then
excerpts of it are converted, so ten films can be compared in hours, not days.

For each conversion it records the wall-clock time, speed (seconds of film
per second), frames per second, CPU time and use, peak memory, output size per
quality, the time to join the download files, SSIM and PSNR per quality
against the original scaled to the same size, the H.264 level, and whether
every chunk starts on a keyframe at the same moment in every quality.

Usage, from services/api, with an empty Docker volume for the work:

    docker run --rm --user root --cpus 3 --memory 4g
      -v <films folder>:/films:ro -v veloraug-bench:/bench
      -v "${PWD}/scripts:/checks:ro" -v <results folder>:/results
      --entrypoint python veloraug-media-worker:<tag>
      /checks/bench_conversion.py /results/films.txt /results/results.jsonl
      [--variants veryfast,superfast,faster] [--clips 3] [--seconds 60]
      [--parallel 2] [--full <film>] [--kind rescore]

--user root lets FFmpeg write to the fresh volume; the films stay read-only.
--kind labels the rows, so a second pass over the same excerpts (for example
after a fix to the scoring) is kept apart from the first.

films.txt holds one path per line, relative to /films. Results are appended
one JSON object per line, so a stopped run can be continued: conversions
already in the file are skipped. Use the same --cpus as the converter's.

See docs/operations/FFMPEG_BENCHMARKS.md.
"""

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, "/srv/api")
from app.media_worker import (  # noqa: E402
    ORIGINAL_INPUT,
    download_command,
    ffmpeg_command,
    ladder,
    parse_probe,
)

FILMS = Path("/films")
WORK = Path("/bench")

# name: (preset, extra output options). "veryfast" is what production runs.
VARIANTS = {
    "veryfast": ("veryfast", []),
    "superfast": ("superfast", []),
    "faster": ("faster", []),
    "veryfast-threads3": ("veryfast", ["-threads", "3"]),
}


def tool(*args, **kwargs):
    return subprocess.run(args, capture_output=True, text=True, **kwargs)


def probe_json(path: Path) -> dict:
    result = tool(
        "ffprobe",
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        *ORIGINAL_INPUT,
        str(path),
    )
    return json.loads(result.stdout or "{}")


def frame_count(path: Path) -> int:
    result = tool(
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-count_packets",
        "-show_entries",
        "stream=nb_read_packets",
        "-of",
        "csv=p=0",
        str(path),
    )
    return int(result.stdout.strip().split(",")[0])


def cut(film: Path, start: float, seconds: float, path: Path) -> None:
    """An excerpt copied as it is, from the keyframe at or before start."""
    if path.exists():
        return
    temporary = path.with_suffix(".part.mkv")
    result = tool(
        "ffmpeg",
        "-v",
        "error",
        "-y",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(film),
        "-t",
        f"{seconds:.3f}",
        "-map",
        "0:v:0",
        "-map",
        "0:a:0?",
        "-c",
        "copy",
        str(temporary),
    )
    if result.returncode != 0:
        raise RuntimeError(f"cutting {film.name}: {result.stderr[-300:]}")
    temporary.rename(path)


def with_variant(command: list[str], preset: str, extra: list[str]) -> list[str]:
    command = list(command)
    command[command.index("-preset") + 1] = preset
    at = command.index("libx264") + 1
    command[at:at] = extra
    return command


def timed(commands: list[tuple[list[str], Path]]) -> tuple[float, list[dict]]:
    """Runs the commands at once. Answers the wall-clock time for all of them,
    and each one's CPU seconds and peak memory, from the kernel."""
    began = time.monotonic()
    running = []
    for command, cwd in commands:
        log = open(cwd / "ffmpeg.log", "wb")
        process = subprocess.Popen(
            command, cwd=cwd, stdout=subprocess.DEVNULL, stderr=log
        )
        running.append((process, log, began))
    usage = []
    for process, log, _ in running:
        _, status, rusage = os.wait4(process.pid, 0)
        process.returncode = os.waitstatus_to_exitcode(status)
        log.close()
        usage.append(
            {
                "code": process.returncode,
                "ended": time.monotonic() - began,
                "cpu_seconds": round(rusage.ru_utime + rusage.ru_stime, 2),
                "peak_mib": round(rusage.ru_maxrss / 1024, 1),
            }
        )
    return time.monotonic() - began, usage


def folder_bytes(path: Path, skip: str = "download.mp4") -> int:
    return sum(
        f.stat().st_size for f in path.rglob("*") if f.is_file() and f.name != skip
    )


def stream_info(path: Path) -> dict:
    data = probe_json(path)
    video = next(s for s in data["streams"] if s["codec_type"] == "video")
    return {
        "width": video["width"],
        "height": video["height"],
        "profile": video.get("profile"),
        "level": video.get("level"),
        "bps": int(data["format"].get("bit_rate") or 0),
    }


# How far, in frames, a rendition may start before or after its original.
MAX_OFFSET = 3
# The seconds of each pairing tried when looking for the right offset.
WINDOW_SECONDS = 15


def frame_rate(path: Path) -> str:
    result = tool(
        "ffprobe",
        "-v",
        "error",
        "-select_streams",
        "v:0",
        "-show_entries",
        "stream=r_frame_rate",
        "-of",
        "csv=p=0",
        str(path),
    )
    return result.stdout.strip().split(",")[0]


def scores(
    rendition: Path,
    original: Path,
    width: int,
    height: int,
    rate: str,
    offset: int,
    seconds: float | None,
    psnr: bool,
) -> tuple[float | None, float | None]:
    """SSIM, and PSNR if asked, with the rendition `offset` frames later
    (or earlier, if negative) than the original."""
    # Both on the original's exact frame grid: an MKV original stores
    # times to the millisecond (0.042 s) and the rendition exact ones
    # (0.041667 s); a frame the encoder repeated lands on the same slot.
    grid = f"setpts=PTS-STARTPTS,fps=fps={rate}:round=near"
    skip_d = f",trim=start_frame={offset},setpts=PTS-STARTPTS" if offset > 0 else ""
    skip_r = f",trim=start_frame={-offset},setpts=PTS-STARTPTS" if offset < 0 else ""
    if psnr:
        graph = (
            f"[0:v]{grid}{skip_d},format=yuv420p,split[d1][d2];"
            f"[1:v]{grid}{skip_r},scale={width}:{height}:flags=bicubic,"
            "format=yuv420p,split[r1][r2];[d1][r1]ssim;[d2][r2]psnr"
        )
    else:
        graph = (
            f"[0:v]{grid}{skip_d},format=yuv420p[d];"
            f"[1:v]{grid}{skip_r},scale={width}:{height}:flags=bicubic,"
            "format=yuv420p[r];[d][r]ssim"
        )
    limit = ["-t", str(seconds)] if seconds else []
    result = tool(
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-i",
        str(rendition),
        "-i",
        str(original),
        "-lavfi",
        graph,
        *limit,
        "-f",
        "null",
        "-",
    )
    ssim = re.search(r"SSIM .*All:([\d.]+)", result.stderr)
    found = re.search(r"PSNR .*average:([\d.inf]+)", result.stderr)
    return (
        float(ssim.group(1)) if ssim else None,
        float(found.group(1)) if found and found.group(1) != "inf" else None,
    )


def quality(rendition: Path, original: Path, width: int, height: int) -> dict:
    """SSIM and PSNR of a rendition against the original scaled to its size.

    The encoder can repeat a frame or start a frame or two apart from the
    original, and pairing frames one off makes good video score badly. So
    each offset up to MAX_OFFSET frames is tried on the first WINDOW_SECONDS,
    the best kept, and the whole excerpt scored with it."""
    rate = frame_rate(original)
    tried = {
        offset: scores(
            rendition, original, width, height, rate, offset, WINDOW_SECONDS, False
        )[0]
        or 0.0
        for offset in range(-MAX_OFFSET, MAX_OFFSET + 1)
    }
    offset = max(tried, key=tried.get)
    ssim, psnr = scores(rendition, original, width, height, rate, offset, None, True)
    return {"ssim": ssim, "psnr": psnr, "offset": offset}


def segment_check(out: Path, names: list[str]) -> dict:
    """Every quality has the same chunk lengths, and each chunk starts on a
    keyframe: what lets a player switch quality between chunks."""
    lengths = {}
    misaligned = 0
    for name in names:
        text = (out / name / "index.m3u8").read_text()
        lengths[name] = [float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text)]
        result = tool(
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "v:0",
            "-skip_frame",
            "nokey",
            "-show_entries",
            "frame=pts_time",
            "-of",
            "csv=p=0",
            str(out / name / "download.mp4"),
        )
        keys = [float(x) for x in re.findall(r"[\d.]+", result.stdout)]
        if not keys:
            misaligned += 1
            continue
        first = keys[0]
        at = 0.0
        for length in lengths[name][:-1]:
            at += length
            if not any(abs(k - first - at) < 0.05 for k in keys):
                misaligned += 1
            # Only the start of each chunk matters.
    same = len({tuple(round(x, 3) for x in v) for v in lengths.values()}) == 1
    all_lengths = [x for v in lengths.values() for x in v[:-1]]
    return {
        "segments": len(next(iter(lengths.values()))),
        "same_in_every_quality": same,
        "chunks_not_on_keyframe": misaligned,
        "longest_chunk": max(all_lengths, default=0.0),
    }


def done_keys(results: Path) -> set:
    if not results.exists():
        return set()
    keys = set()
    for line in results.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        keys.add((row.get("kind"), row.get("variant"), row.get("clip")))
    return keys


def append(results: Path, row: dict) -> None:
    with results.open("a") as handle:
        handle.write(json.dumps(row) + "\n")
    print(json.dumps(row), flush=True)


def environment() -> dict:
    cpu = ""
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.lower().startswith(("model name", "cpu part")):
            cpu = line.split(":", 1)[1].strip()
            break
    quota = Path("/sys/fs/cgroup/cpu.max")
    memory = Path("/sys/fs/cgroup/memory.max")
    return {
        "kind": "environment",
        "machine": platform.machine(),
        "cpu": cpu,
        "cores_seen": os.cpu_count(),
        "cpu_quota": quota.read_text().strip() if quota.exists() else None,
        "memory_limit": memory.read_text().strip() if memory.exists() else None,
        "ffmpeg": tool("ffmpeg", "-version").stdout.splitlines()[0],
        "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


class Film:
    def __init__(self, index: int, relative: str):
        self.index = index
        self.path = FILMS / relative
        data = probe_json(self.path)
        self.probe = parse_probe(data)
        self.rungs = ladder(self.probe)
        self.audio = any(s.get("codec_type") == "audio" for s in data["streams"])
        video = next(s for s in data["streams"] if s["codec_type"] == "video")
        audio = next((s for s in data["streams"] if s["codec_type"] == "audio"), {})
        self.describe = {
            "film": index,
            "source": (
                f"{video['codec_name']} {video.get('profile', '')} "
                f"{self.probe.width}x{self.probe.height} "
                f"{video.get('r_frame_rate')} {video.get('pix_fmt')}"
            ),
            "audio": f"{audio.get('codec_name')} {audio.get('channels')}ch",
            "minutes": round(self.probe.duration_seconds / 60, 1),
            "source_video_mbps": round((self.probe.video_bps or 0) / 1e6, 2),
            "ladder": [f"{r.name}@{r.video_bps}" for r in self.rungs],
        }

    def clips(self, count: int, seconds: float) -> list[tuple[str, Path]]:
        folder = WORK / "clips"
        folder.mkdir(parents=True, exist_ok=True)
        made = []
        for n in range(count):
            share = (n + 1) / (count + 1)
            start = self.probe.duration_seconds * share
            name = f"f{self.index:02d}c{n}"
            path = folder / f"{name}.mkv"
            cut(self.path, start, seconds, path)
            made.append((name, path))
        return made


def convert(
    film: Film,
    clip: str,
    source: Path,
    variant: str,
    measure: bool,
    kind: str = "conversion",
) -> dict:
    preset, extra = VARIANTS[variant]
    out = WORK / "out" / f"{variant}-{clip}"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    command = with_variant(
        ffmpeg_command(source, film.rungs, film.audio), preset, extra
    )
    seconds = float(probe_json(source)["format"]["duration"])
    frames = frame_count(source)
    wall, (usage,) = timed([(command, out)])
    row = {
        "kind": kind,
        "variant": variant,
        "clip": clip,
        **film.describe,
        "seconds": round(seconds, 2),
        "frames": frames,
        "code": usage["code"],
        "wall_seconds": round(wall, 2),
        "speed": round(seconds / wall, 3),
        "seconds_per_film_second": round(wall / seconds, 3),
        "fps": round(frames / wall, 1),
        "cpu_seconds": usage["cpu_seconds"],
        "cpu_percent": round(100 * usage["cpu_seconds"] / wall),
        "peak_mib": usage["peak_mib"],
    }
    if usage["code"] != 0:
        row["error"] = (out / "ffmpeg.log").read_text(errors="replace")[-300:]
        return row
    began = time.monotonic()
    for rung in film.rungs:
        tool(*download_command(rung.name), cwd=out)
    row["download_join_seconds"] = round(time.monotonic() - began, 2)
    row["hls_bytes"] = folder_bytes(out)
    row["download_bytes"] = sum(
        (out / r.name / "download.mp4").stat().st_size for r in film.rungs
    )
    renditions = {}
    for rung in film.rungs:
        info = stream_info(out / rung.name / "download.mp4")
        entry = {
            "size": f"{info['width']}x{info['height']}",
            "level": info["level"],
            "profile": info["profile"],
            "hls_bytes": folder_bytes(out / rung.name),
            "mbps": round(info["bps"] / 1e6, 3),
            # More or fewer frames than the original would shift the pairing.
            "frames": frame_count(out / rung.name / "download.mp4"),
        }
        if measure:
            entry.update(
                quality(
                    out / rung.name / "download.mp4",
                    source,
                    info["width"],
                    info["height"],
                )
            )
        renditions[rung.name] = entry
    row["renditions"] = renditions
    row["chunks"] = segment_check(out, [r.name for r in film.rungs])
    shutil.rmtree(out, ignore_errors=True)
    return row


def parallel(films: list[Film], clips: dict, jobs: int) -> dict:
    """Converts `jobs` clips at once, with the production settings, to see
    whether more than one conversion at a time adds throughput."""
    picked = []
    for film in films:
        for clip, source in clips[film.index]:
            picked.append((film, clip, source))
            break
    picked = picked[:jobs]
    commands, seconds = [], 0.0
    for film, clip, source in picked:
        out = WORK / "out" / f"parallel-{clip}"
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        commands.append((ffmpeg_command(source, film.rungs, film.audio), out))
        seconds += float(probe_json(source)["format"]["duration"])
    wall, usage = timed(commands)
    for _, out in commands:
        shutil.rmtree(out, ignore_errors=True)
    return {
        "kind": "parallel",
        "variant": f"veryfast x{jobs}",
        "clip": ",".join(c for _, c, _ in picked),
        "jobs": jobs,
        "seconds": round(seconds, 2),
        "wall_seconds": round(wall, 2),
        "speed": round(seconds / wall, 3),
        "cpu_seconds": round(sum(u["cpu_seconds"] for u in usage), 2),
        "cpu_percent": round(100 * sum(u["cpu_seconds"] for u in usage) / wall),
        "peak_mib_each": [u["peak_mib"] for u in usage],
        "codes": [u["code"] for u in usage],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("films")
    parser.add_argument("results")
    parser.add_argument("--variants", default="veryfast,superfast,faster")
    parser.add_argument("--clips", type=int, default=3)
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--parallel", type=int, default=0)
    parser.add_argument("--parallel-sets", type=int, default=3)
    parser.add_argument("--full", type=int, default=None, help="film number")
    parser.add_argument("--no-quality", action="store_true")
    # Converts and scores again, as rows of this kind, beside the first run's.
    parser.add_argument("--kind", default="conversion")
    args = parser.parse_args()

    results = Path(args.results)
    done = done_keys(results)
    append(results, environment())
    names = [
        line.strip()
        for line in Path(args.films).read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    films = [Film(i, name) for i, name in enumerate(names, 1)]
    clips = {film.index: film.clips(args.clips, args.seconds) for film in films}

    for variant in args.variants.split(","):
        for film in films:
            for clip, source in clips[film.index]:
                if (args.kind, variant, clip) in done:
                    continue
                append(
                    results,
                    convert(
                        film, clip, source, variant, not args.no_quality, args.kind
                    ),
                )

    if args.parallel > 1:
        for offset in range(args.parallel_sets):
            group = films[offset * args.parallel :][: args.parallel]
            if len(group) < args.parallel:
                break
            row = parallel(group, clips, args.parallel)
            if ("parallel", row["variant"], row["clip"]) not in done:
                append(results, row)

    if args.full is not None:
        film = films[args.full - 1]
        if ("full", "veryfast", film.path.name) not in done:
            row = convert(film, film.path.name, film.path, "veryfast", False)
            row["kind"] = "full"
            append(results, row)
    return 0


if __name__ == "__main__":
    sys.exit(main())
