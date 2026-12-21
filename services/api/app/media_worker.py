"""The media worker: checks each received upload and converts it to HLS.

It takes one 'received' original at a time from Neon, as veloraug_media. It
checks the file with FFprobe, then converts it in one FFmpeg pass to every
quality from 360p to 1080p that the original can fill, never larger. All
qualities are H.264 video and stereo AAC sound, in 6-second fMP4 chunks, with
a keyframe every 2 seconds in every quality, so a player can switch between
them cleanly. See "Conversion" in docs/step-07a-uploads-plan.md.

States: received -> checking -> converting -> publishing -> ready, or
refused or failed. While converting and publishing, it writes how far it has
got, from FFmpeg's own progress and the bytes sent to R2, as a whole
percentage the admin's Drafts tab shows.

Since migration 0022 the lifecycle is also recorded in the database, so it
survives a restart (see docs/architecture/MEDIA_LIFECYCLE.md):
- a lease (lease_owner, lease_expires_at) marks the worker holding an
  original. A heartbeat renews it, and only an expired lease is recovered;
- attempts, next_attempt_at and failure_code hold retries and why. A
  transient failure, such as the converter restarting, waits and is tried
  again, a few times. Running out of storage space defers the original
  without counting as a failure, and is never a reason to delete anything;
- work that frees disk, removing and publishing, goes before converting;
- nothing is claimed, published or removed while a media folder is missing
  or isn't the media volume (VELORAUG_MEDIA_ROOT_MARKER).

With R2 set up, it publishes each converted original, see
app/media_publisher.py, and removes originals marked 'removing'. Without R2, a
converted original waits in 'publishing', with its HLS files in the output
folder, until R2 is set up. It also deletes the rows of editions an admin
deleted, once their files are gone.

Run with:

    python -m app.media_worker
"""

import errno
import json
import logging
import math
import os
import random
import re
import shutil
import signal
import socket
import subprocess
import threading
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path

from pydantic import Field

from app import audit
from app.db import Database, DatabaseUnavailable
from app.media_hooks import MediaSettings
from app.media_publisher import (
    MAX_CONNECTIONS,
    UPLOAD_WORKERS,
    Publisher,
    PublishError,
    R2Settings,
    R2Store,
    remove_tree,
)
from app.playback import DOWNLOAD_FILE

logger = logging.getLogger("veloraug.media_worker")

ORIGINAL_INPUT = [
    "-protocol_whitelist",
    "file",
    "-format_whitelist",
    "mov,mp4,m4a,3gp,3g2,mj2,matroska,webm,avi,mpegts,mpeg,flv",
]
MAX_CONVERSION_SECONDS = 12 * 60 * 60
MAX_JOIN_SECONDS = 30 * 60
MAX_IDLE_SECONDS = 10 * 60
MIN_FREE_BYTES = 1024**3
MAX_OUTPUT_BYTES = 80 * 1024**3
MAX_LOG_BYTES = 8192
TOOL_ENV = {"PATH": os.defpath, "LANG": "C.UTF-8"}
if os.name == "nt":
    TOOL_ENV["SystemRoot"] = os.environ.get("SystemRoot", r"C:\Windows")


@dataclass(frozen=True)
class Rung:
    """One quality: the box a picture is scaled to fit, and its bitrates."""

    name: str
    width: int
    height: int
    video_bps: int
    audio_bps: int


LADDER = (
    Rung("360p", 640, 360, 800_000, 96_000),
    Rung("480p", 854, 480, 1_400_000, 128_000),
    Rung("720p", 1280, 720, 2_800_000, 128_000),
    Rung("1080p", 1920, 1080, 5_000_000, 128_000),
)
# A quality never gets more video bitrate than the original's: more bits
# can't add detail the original doesn't have, only size in R2 and time to
# publish. Never below this, so a wrongly reported bitrate can't make a film
# unwatchable.
MIN_VIDEO_BPS = 400_000
# Each quality gets at most this share of the bitrate of the one above it,
# so no two qualities are nearly the same size.
STEP = 0.6
# The lowest quality is left out when it would have this share of the top's
# bitrate or more: it would save viewers almost nothing.
NEAR_TOP = 0.8
# An original this close to a quality's size counts as filling it: a VJ file
# cropped to 1916×1076 is still 1080p. Its picture is then scaled up by at
# most 1%, which adds no visible softness.
FILL_TOLERANCE = 0.99
# x264's quality target, under each quality's bitrate cap. 23 is x264's own
# default; lower is better and larger.
CRF = 23
# Audio assumed when a file reports a total bitrate but not its audio's.
ASSUMED_AUDIO_BPS = 128_000
SEGMENT_SECONDS = 6
KEYFRAME_SECONDS = 2
ATTEMPTS = 3
# An upload left in 'uploading' this long, with a complete file, missed its
# post-finish hook.
STALE_UPLOAD_SECONDS = 120
# After a failed publish or removal, wait this long times the failures so far.
RETRY_SECONDS = 60
# Progress is written at most this often, or sooner after this big a step,
# so a long film costs a few hundred small updates, not thousands.
PROGRESS_SECONDS = 5
PROGRESS_STEP = 5

# Why an original failed or waits, in media_originals.failure_code. Stable
# names, for alerts and the admin's dashboard; the reason column keeps the
# sentence shown to the owner.
INSUFFICIENT_STORAGE = "insufficient_storage"
OUTPUT_LIMIT = "output_limit"
TIMEOUT = "timeout"
STALLED = "stalled"
FFMPEG_FAILED = "ffmpeg_failed"
CONVERTER_UNAVAILABLE = "converter_unavailable"
CONVERTER_IO = "converter_io"
WORKER_IO = "worker_io"
MISSING_SOURCE = "missing_source"
PROBE_TIMEOUT = "probe_timeout"
PUBLISH_FAILED = "publish_failed"
VERIFICATION_FAILED = "verification_failed"
REMOVE_FAILED = "remove_failed"
# Worth trying again: the converter or a disk was briefly away.
TRANSIENT = frozenset({CONVERTER_UNAVAILABLE, CONVERTER_IO, WORKER_IO})
# The states in which a worker holds an original under a lease.
LEASED = ("checking", "converting", "publishing", "removing")
# Draining, for deploys: while DRAIN_NAME exists in the worker's drain folder
# (/tmp, which is in memory and starts empty with each container), it finishes
# what it holds and takes nothing new, then writes DRAINED_NAME beside it.
# infra/deploy.sh --media-wait uses them. A file, not a signal: a worker from
# before draining ignores it, where an unknown signal would kill it.
DRAIN_DIR = Path("/tmp")
DRAIN_NAME = "veloraug-drain"
DRAINED_NAME = "veloraug-drained"


class Refused(Exception):
    """The file can't be made into a movie. The message is shown to the owner."""


class ConversionFailed(Exception):
    """FFmpeg failed. The message is shown to the owner; code says why, as one
    of the failure codes above."""

    def __init__(self, message: str, code: str = FFMPEG_FAILED) -> None:
        super().__init__(message)
        self.code = code


class Stopping(Exception):
    """The worker was told to stop (Docker's SIGTERM, on a deploy) in the
    middle of an original. The original is handed back as it was, at once and
    not counted as a failure, for the next worker to take."""


class ConverterUnavailable(ConversionFailed):
    """The converter couldn't be reached, or stopped mid-answer. Nothing is
    known about the file, so it is tried again later, never refused."""

    def __init__(self, message: str = "The converter isn't available.") -> None:
        super().__init__(message, CONVERTER_UNAVAILABLE)


@dataclass(frozen=True)
class Policy:
    """How the worker retries, defers and protects storage. Every value comes
    from a VELORAUG_MEDIA_* setting in production; see WorkerSettings."""

    # Names this worker in leases. The container's host name, which stays the
    # same across a restart, so a restarted worker takes back its own work.
    worker_id: str = field(default_factory=lambda: socket.gethostname()[:100])
    lease_seconds: int = 300
    recover_seconds: int = 60
    # Transient failures (converter away, I/O) before an original is failed.
    conversion_attempts: int = 4
    publish_attempts: int = 6
    retry_base_seconds: int = RETRY_SECONDS
    retry_max_seconds: int = 3600
    # How long an original waits after running out of storage space.
    storage_retry_seconds: int = 300
    # Output, HLS and download files together, as a multiple of the original.
    # Measured 2.0-3.1x on VeloraUG's films: see MEDIA_STORAGE_AUDIT.md.
    output_ratio: float = 3.5
    # Kept free on the output disk beyond a conversion's own estimate.
    conversion_reserve_bytes: int = 2 * 1024**3
    # Removals and publishes in a row before one conversion is let through,
    # so a large deletion can't stall the queue.
    cleanup_per_cycle: int = 5
    # False for a clean-up worker: it removes and publishes, and never
    # converts, so a deleted draft goes in a minute even while a long film
    # converts. The converting worker still cleans up too, between films.
    converts: bool = True
    # An upload with no new bytes for this long stops holding disk space for
    # upload admission. Proposed default; see the remediation plan.
    reservation_idle_seconds: int = 24 * 3600
    # A file every media folder must hold, or nothing is touched. Its text
    # must be volume_id when that is set. None turns the check off.
    root_marker: str | None = None
    volume_id: str | None = None


def backoff_seconds(policy: Policy, failures: int, rand=random.random) -> int:
    """Exponential, capped, with 20% jitter either way, so retries after a
    shared outage don't all arrive at once."""
    base = min(
        policy.retry_max_seconds,
        policy.retry_base_seconds * 2 ** max(0, failures - 1),
    )
    return max(1, int(base * (0.8 + 0.4 * rand())))


@dataclass(frozen=True)
class Probe:
    width: int
    height: int
    duration_seconds: float
    video_codec: str
    audio_codec: str | None
    # The file's own tags, for suggesting the VJ's credit. Never trusted.
    credit_hints: str | None = None
    # The original's video bitrate, when it can be told. Caps every quality.
    video_bps: int | None = None


# Tags that sometimes name the VJ, in the file or its first video track.
CREDIT_TAGS = ("title", "artist", "album_artist", "comment", "description")
MAX_CREDIT_HINTS = 500


def credit_hints(data: dict) -> str | None:
    """The tags in CREDIT_TAGS, as "tag: value" on one line each, or None.

    Tag names are matched ignoring case. Values are cut to plain text on one
    line, and the whole to MAX_CREDIT_HINTS characters."""
    sources = [data.get("format") or {}]
    sources += [s for s in data.get("streams") or [] if s.get("codec_type") == "video"][
        :1
    ]
    lines: list[str] = []
    for source in sources:
        tags = {str(k).lower(): v for k, v in (source.get("tags") or {}).items()}
        for name in CREDIT_TAGS:
            value = " ".join(str(tags.get(name) or "").split())
            value = "".join(ch for ch in value if ch.isprintable())
            line = f"{name}: {value}"
            if value and line not in lines:
                lines.append(line)
    text = "\n".join(lines)[:MAX_CREDIT_HINTS].strip()
    return text or None


def _bps(value) -> int | None:
    try:
        number = int(float(value))
    except (TypeError, ValueError):
        return None
    return number if number > 0 else None


def _stream_bps(stream: dict | None) -> int | None:
    """A stream's bitrate, from FFprobe, or from the BPS tag Matroska files
    carry instead, such as BPS-eng."""
    if not stream:
        return None
    found = _bps(stream.get("bit_rate"))
    if found:
        return found
    for name, value in (stream.get("tags") or {}).items():
        if str(name).upper().split("-")[0] == "BPS":
            found = _bps(value)
            if found:
                return found
    return None


def source_video_bps(
    data: dict, video: dict, audio: dict | None, duration: float
) -> int | None:
    """The original's video bitrate: the video track's own, or else the
    whole file's less its audio. None when the file says neither."""
    found = _stream_bps(video)
    if found:
        return found
    form = data.get("format") or {}
    total = _bps(form.get("bit_rate"))
    if total is None:
        size = _bps(form.get("size"))
        total = int(size * 8 / duration) if size and duration > 0 else None
    if total is None:
        return None
    if audio is not None:
        total -= _stream_bps(audio) or ASSUMED_AUDIO_BPS
    return total if total > 0 else None


def _rotation(stream: dict) -> int:
    for item in stream.get("side_data_list") or []:
        if "rotation" in item:
            return int(float(item["rotation"]))
    rotate = (stream.get("tags") or {}).get("rotate")
    return int(float(rotate)) if rotate else 0


def parse_probe(data: dict) -> Probe:
    """What FFprobe found, or the reason the file is refused."""
    streams = data.get("streams") or []
    if len(streams) > 32:
        raise Refused("The file has too many tracks.")
    video = next(
        (
            s
            for s in streams
            if s.get("codec_type") == "video"
            and not (s.get("disposition") or {}).get("attached_pic")
        ),
        None,
    )
    if video is None:
        raise Refused("No video track found.")
    width, height = int(video.get("width") or 0), int(video.get("height") or 0)
    if width <= 0 or height <= 0:
        raise Refused("The video's size can't be read.")
    if width * height > 4096 * 2304:
        raise Refused("The video exceeds the supported pixel count.")
    # FFmpeg turns a phone's sideways video upright, so the upright size counts.
    if abs(_rotation(video)) % 180 == 90:
        width, height = height, width
    duration = 0.0
    for source in (data.get("format") or {}, video):
        try:
            duration = float(source.get("duration") or 0)
        except (TypeError, ValueError):
            duration = 0.0
        if duration > 0:
            break
    if duration <= 0:
        raise Refused("The file's length can't be read.")
    if not math.isfinite(duration) or duration > 8 * 3600:
        raise Refused("The video exceeds the supported duration.")
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    probe = Probe(
        width=width,
        height=height,
        duration_seconds=round(duration, 3),
        video_codec=str(video.get("codec_name") or "unknown")[:50],
        audio_codec=str(audio.get("codec_name") or "unknown")[:50] if audio else None,
        credit_hints=credit_hints(data),
        video_bps=source_video_bps(data, video, audio, duration),
    )
    if not ladder(probe):
        raise Refused(
            f"The video is {width}×{height}. VeloraUG needs at least 360 lines, "
            "or 640 pixels across."
        )
    return probe


def ladder(probe: Probe) -> list[Rung]:
    """The qualities made from an original, lowest first.

    Only qualities the original can fill in at least one direction, within
    FILL_TOLERANCE, so a picture is never made more than 1% larger. A wide
    film, 1920×800, gets 1080p, and so does one cropped to 1916×1076.

    When the original's bitrate is known, the ladder is sized from it:
    - the top quality gets at most the original's bitrate;
    - each quality below gets at most STEP of the one above it;
    - a middle quality that would come out too close to the lowest is left
      out, and so is the lowest when it would be almost the top.
    A typical VJ file, 1080p at 2.4 Mbit/s, gets 1080p at 2.4, 720p at 1.44
    and 360p at 0.8: about 2.6 GB for 75 minutes instead of 4.3 GB with
    480p and a 720p as large as 1080p. A rich original keeps the full table."""
    rungs = [
        r
        for r in LADDER
        if probe.width >= r.width * FILL_TOLERANCE
        or probe.height >= r.height * FILL_TOLERANCE
    ]
    if probe.video_bps is None or not rungs:
        return rungs
    cap = max(probe.video_bps, MIN_VIDEO_BPS)
    top, *below = reversed(rungs)
    lowest = rungs[0]
    kept = [replace(top, video_bps=min(top.video_bps, cap))]
    for rung in below:
        bps = max(min(rung.video_bps, int(kept[-1].video_bps * STEP)), MIN_VIDEO_BPS)
        if rung is lowest:
            if bps < kept[0].video_bps * NEAR_TOP:
                kept.append(replace(rung, video_bps=bps))
        elif bps >= lowest.video_bps / STEP:
            kept.append(replace(rung, video_bps=bps))
    return kept[::-1]


def ffmpeg_command(source: Path, rungs: list[Rung], has_audio: bool) -> list[str]:
    """One FFmpeg run making every quality, written to the current folder."""
    count = len(rungs)
    labels = [f"v{i}" for i in range(count)]
    split = f"[0:v:0]split={count}" + "".join(f"[s{i}]" for i in range(count))
    scales = [
        f"[s{i}]scale=w={r.width}:h={r.height}:force_original_aspect_ratio=decrease"
        f":force_divisible_by=2[{labels[i]}]"
        for i, r in enumerate(rungs)
    ]
    command = [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-y",
        "-v",
        "error",
        # key=value lines on stdout, such as out_time_us=, for progress.
        "-progress",
        "pipe:1",
        "-nostats",
        *ORIGINAL_INPUT,
        "-i",
        str(source),
        "-filter_complex",
        ";".join([split, *scales]),
    ]
    for label in labels:
        command += ["-map", f"[{label}]"]
    if has_audio:
        command += ["-map", "0:a:0"] * count
    command += [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-profile:v",
        "high",
        "-pix_fmt",
        "yuv420p",
        "-sc_threshold",
        "0",
        "-force_key_frames",
        f"expr:gte(t,n_forced*{KEYFRAME_SECONDS})",
    ]
    # Capped quality: each scene gets the bits it needs for CRF's quality,
    # and never more than the quality's bitrate. Easy scenes cost less. On
    # two clips of a VJ file, 35-42% smaller than a fixed bitrate, with the
    # same SSIM and the same time to convert.
    command += ["-crf", str(CRF)]
    for i, r in enumerate(rungs):
        command += [
            f"-maxrate:v:{i}",
            str(r.video_bps),
            f"-bufsize:v:{i}",
            str(r.video_bps * 2),
        ]
    if has_audio:
        command += ["-c:a", "aac", "-ac", "2"]
        for i, r in enumerate(rungs):
            command += [f"-b:a:{i}", str(r.audio_bps)]
    streams = " ".join(
        f"v:{i}" + (f",a:{i}" if has_audio else "") + f",name:{r.name}"
        for i, r in enumerate(rungs)
    )
    command += [
        "-max_muxing_queue_size",
        "1024",
        "-f",
        "hls",
        "-hls_time",
        str(SEGMENT_SECONDS),
        "-hls_playlist_type",
        "vod",
        "-hls_segment_type",
        "fmp4",
        "-hls_flags",
        "independent_segments",
        "-hls_fmp4_init_filename",
        "init.mp4",
        "-hls_segment_filename",
        "%v/seg_%05d.m4s",
        "-master_pl_name",
        "master.m3u8",
        "-var_stream_map",
        streams,
        "%v/index.m3u8",
    ]
    return command


def download_command(quality: str) -> list[str]:
    """Joins one quality's init file and chunks into <quality>/download.mp4,
    copying the video and sound as they are, with the index at the start so
    it plays before it has fully downloaded. Run from the output folder."""
    return [
        "ffmpeg",
        "-hide_banner",
        "-nostdin",
        "-y",
        "-i",
        f"{quality}/index.m3u8",
        "-map",
        "0",
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        f"{quality}/{DOWNLOAD_FILE}",
    ]


def playlist_seconds(text: str) -> float:
    """How long a quality's playlist says its video is."""
    return sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", text))


def measure_seconds(source: str, run=subprocess.run) -> float | None:
    """How long a video file is, by FFprobe, from its index alone: a local
    path, or an address it can read. None if it can't be read."""
    try:
        result = run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "csv=p=0",
                source,
            ],
            capture_output=True,
            text=True,
            timeout=120,
        )
        return float((result.stdout or "").strip())
    except (ValueError, OSError, subprocess.TimeoutExpired):
        return None


def length_matches(got: float | None, want: float) -> bool:
    """A joined file as long as its playlist: within 2 s, or 0.5% of it.
    Shorter means chunks were missing when it was joined."""
    return got is not None and abs(got - want) <= max(2.0, want * 0.005)


_OUT_TIME = re.compile(r"^out_time_(?:us|ms)=(\d+)$")


def progress_percent(line: str, duration_seconds: float) -> int | None:
    """The percentage an FFmpeg -progress line shows, or None. Its out_time
    is in microseconds, whether it is called _us or, in old builds, _ms.
    Never 100: that is for when the files are checked."""
    match = _OUT_TIME.match(line.strip())
    if not match or duration_seconds <= 0:
        return None
    done = int(match.group(1)) / 1_000_000 / duration_seconds
    return max(0, min(99, int(done * 100)))


def output_size(folder: Path) -> int:
    total = 0
    for path in folder.rglob("*"):
        if path.is_file():
            try:
                total += path.stat().st_size
            except FileNotFoundError:
                continue
    return total


def stream_process(
    command: list[str], cwd: Path, on_line: Callable[[str], None]
) -> subprocess.CompletedProcess:
    """Forward progress, bound the stderr tail and stop stalled conversions."""
    with subprocess.Popen(
        command,
        cwd=cwd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=TOOL_ENV,
        start_new_session=os.name == "posix",
    ) as process:
        assert process.stdout is not None and process.stderr is not None
        tail = bytearray()
        stop = threading.Event()
        failure = []
        last_progress = time.monotonic()
        position = -1

        def drain_errors():
            while chunk := process.stderr.read1(4096):
                tail.extend(chunk)
                del tail[:-MAX_LOG_BYTES]

        def disk_problem():
            try:
                if shutil.disk_usage(cwd).free < MIN_FREE_BYTES:
                    return (
                        "Media conversion ran out of storage space.",
                        INSUFFICIENT_STORAGE,
                    )
                if output_size(cwd) > MAX_OUTPUT_BYTES:
                    return ("Media conversion exceeded its output limit.", OUTPUT_LIMIT)
            except OSError:
                # The folder is gone: deleted under FFmpeg, as when a stopping
                # worker hands the conversion back, or its volume went away.
                # Nothing written can be kept. Before, this ended the check
                # itself, and with it the time and stall limits.
                return ("Media conversion's folder disappeared.", CONVERTER_IO)
            return None

        def supervise():
            deadline = time.monotonic() + MAX_CONVERSION_SECONDS
            while not stop.wait(1):
                if process.poll() is not None:
                    return
                # Each its own code: running out of disk is the server's
                # problem and waits, the others are the film's and fail it.
                # Before 0022 both disk cases read "output limit".
                if time.monotonic() >= deadline:
                    failure.append(
                        ("Media conversion exceeded its time limit.", TIMEOUT)
                    )
                elif time.monotonic() - last_progress >= MAX_IDLE_SECONDS:
                    failure.append(
                        ("Media conversion stopped making progress.", STALLED)
                    )
                elif (problem := disk_problem()) is not None:
                    failure.append(problem)
                if failure:
                    try:
                        if os.name == "posix":
                            os.killpg(process.pid, signal.SIGKILL)
                        else:
                            process.kill()
                    except ProcessLookupError:
                        pass
                    return

        stderr = threading.Thread(target=drain_errors)
        watchdog = threading.Thread(target=supervise)
        stderr.start()
        watchdog.start()
        try:
            while line := process.stdout.readline(4096):
                text = line.decode("utf-8", errors="replace").rstrip("\n")
                if match := re.fullmatch(r"out_time_us=([0-9]{1,18})", text):
                    current = int(match[1])
                    if current > position:
                        position = current
                        last_progress = time.monotonic()
                on_line(text)
        except BaseException:
            process.kill()
            raise
        finally:
            stop.set()
            watchdog.join()
            code = process.wait()
            stderr.join()
        if failure:
            raise ConversionFailed(*failure[0])
        return subprocess.CompletedProcess(
            command, code, "", tail.decode("utf-8", errors="replace")
        )


def last_line(text: str, source: Path) -> str:
    """FFmpeg's last error line, without the server's paths."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    line = lines[-1] if lines else "no message"
    for path in {str(source), source.as_posix()}:
        line = line.replace(path, "the upload")
    return line[:300]


class Worker:
    def __init__(
        self,
        database: Database,
        upload_dir: Path,
        output_dir: Path,
        run: Callable[..., subprocess.CompletedProcess] = subprocess.run,
        clock: Callable[[], float] = time.monotonic,
        publisher: Publisher | None = None,
        stream: Callable[..., subprocess.CompletedProcess] | None = None,
        policy: Policy | None = None,
        cleaner=None,
        alerts=None,
        stop: threading.Event | None = None,
        drain_dir: Path | None = None,
    ) -> None:
        self.database = database
        # Set by SIGTERM: what is in hand is handed back, then the loop ends.
        self.stop = stop or threading.Event()
        # Where the drain files are (see DRAIN_NAME). None: never drains.
        self.drain_dir = drain_dir
        # app.media_alerts.Alerts, checked every minute with the capacity
        # report. None: no alerts.
        self.alerts = alerts
        # app.media_cleanup.Cleaner, for routine cleanup. It acts only when
        # cleanup is enabled and categories are set for it to do by itself.
        self.cleaner = cleaner
        self.upload_dir = upload_dir
        self.output_dir = output_dir
        self.run = run
        self.clock = clock
        self.publisher = publisher
        self.policy = policy or Policy()
        # FFmpeg's conversion, read line by line for its progress. A `run`
        # given in tests answers it too, with its stdout read afterwards.
        if stream is None:
            stream = stream_process if run is subprocess.run else self._run_then_read
        self.stream = stream
        # The last progress written: original ID -> (percent, when).
        self._progress: dict[uuid.UUID, tuple[int, float]] = {}
        # What this worker holds right now, for the heartbeat.
        self._active: set[uuid.UUID] = set()
        self._last_recover = float("-inf")
        self._cleanup_streak = 0
        # Rate limits for repeated warnings: name -> last time logged.
        self._noted: dict[str, float] = {}

    # --- The queue, in Neon -------------------------------------------------

    def recover(self) -> int:
        """Puts back originals a stopped worker was in the middle of: those
        'checking' or 'converting' whose lease has run out, has no owner (from
        before 0022), or is this worker's own from before it restarted. A
        live lease of another worker is left alone."""
        with self.database.anonymous() as conn:
            return conn.execute(
                """
                update public.media_originals
                set state = 'received', updated_at = now(), progress = null,
                    lease_owner = null, lease_expires_at = null
                where state in ('checking', 'converting')
                  and (lease_expires_at is null or lease_expires_at < now()
                       or lease_owner = %s)
                """,
                (self.policy.worker_id,),
            ).rowcount

    def _maybe_recover(self) -> None:
        """recover() now and then, not only at start-up, so the work of a
        worker that was replaced, and whose lease ran out, is picked up."""
        now = self.clock()
        if now - self._last_recover >= self.policy.recover_seconds:
            self._last_recover = now
            with self.database.anonymous() as conn:
                # Not this worker's own, which is still in hand.
                count = conn.execute(
                    """
                    update public.media_originals
                    set state = 'received', updated_at = now(), progress = null,
                        lease_owner = null, lease_expires_at = null
                    where state in ('checking', 'converting')
                      and lease_expires_at < now()
                    """
                ).rowcount
            if count:
                logger.warning("put back %s original(s) whose lease ran out", count)

    def heartbeat(self) -> int:
        """Renews the lease on what this worker holds."""
        held = list(self._active)
        if not held:
            return 0
        with self.database.anonymous() as conn:
            return conn.execute(
                """
                update public.media_originals
                set lease_expires_at = now() + make_interval(secs => %s)
                where id = any(%s) and lease_owner = %s
                """,
                (self.policy.lease_seconds, held, self.policy.worker_id),
            ).rowcount

    def keep_leases(self, stop: threading.Event) -> None:
        while not stop.wait(max(5, self.policy.lease_seconds // 3)):
            try:
                self.heartbeat()
            except DatabaseUnavailable:
                logger.warning("lease not renewed: database unavailable")

    def storage_problem(self) -> str | None:
        """Why the media folders can't be trusted right now, or None.

        A missing folder, one that is a symbolic link, or one without the
        volume's marker file means the media volume may not be mounted: the
        folder would then be an empty one on the boot disk. Every upload would
        look missing, and new files would fill the boot disk. So the worker
        does nothing until it is back."""
        roots = (self.upload_dir, self.output_dir)
        for root in roots:
            if root.is_symlink():
                return "root_symlink"
            if not root.is_dir():
                return "root_missing"
        for root in roots:
            marker_name = self.policy.root_marker
            if marker_name:
                marker = root / marker_name
                if marker.is_symlink() or not marker.is_file():
                    return "marker_missing"
                if self.policy.volume_id:
                    try:
                        text = marker.read_text(encoding="utf-8").strip()
                    except OSError:
                        return "marker_missing"
                    if text != self.policy.volume_id:
                        return "volume_mismatch"
        return None

    def _note(self, name: str, every: float = 300, **fields) -> None:
        """An audit event at most once per `every` seconds."""
        now = self.clock()
        if now - self._noted.get(name, float("-inf")) >= every:
            self._noted[name] = now
            audit.event(name, level=logging.WARNING, **fields)

    def sweep_finished_uploads(self) -> int:
        """Receives uploads whose file is complete but whose post-finish hook
        was missed, such as when the database was briefly unreachable.

        tusd v2's file store never updates Offset in the .info file: it reads
        the offset from the data file's size. So an upload is complete when
        its data file has every declared byte and hasn't changed for
        STALE_UPLOAD_SECONDS. The .info Offset still counts, for older tusd."""
        with self.database.anonymous() as conn:
            waiting = conn.execute(
                """
                select id, size_bytes from public.media_originals
                where state = 'uploading'
                  and updated_at < now() - make_interval(secs => %s)
                """,
                (STALE_UPLOAD_SECONDS,),
            ).fetchall()
        found = 0
        for original_id, size in waiting:
            data = self.upload_dir / str(original_id)
            info = self.upload_dir / f"{original_id}.info"
            try:
                offset = json.loads(info.read_text(encoding="utf-8")).get("Offset")
            except (OSError, ValueError):
                continue
            complete = offset == size
            if not complete:
                try:
                    stat = data.lstat()
                except OSError:
                    continue
                complete = (
                    not data.is_symlink()
                    and stat.st_size == size
                    and time.time() - stat.st_mtime >= STALE_UPLOAD_SECONDS
                )
            if complete:
                with self.database.anonymous() as conn:
                    found += conn.execute(
                        """
                        update public.media_originals
                        set state = 'received', updated_at = now()
                        where id = %s and state = 'uploading'
                        """,
                        (original_id,),
                    ).rowcount
        return found

    def conversion_budget(self) -> int:
        """The largest original that can be converted now, in bytes: what the
        output disk has free, less the reserve, divided by how much output an
        original makes. Its own source is already on disk."""
        free = shutil.disk_usage(self.output_dir).free
        room = free - self.policy.conversion_reserve_bytes
        return max(0, int(room / self.policy.output_ratio))

    def claim(self) -> uuid.UUID | None:
        """Takes the oldest received original that is due and fits on the
        disk, under this worker's lease. One that doesn't fit stays queued
        and a smaller one may go first: running out of space is never a
        reason to fail or delete one."""
        budget = self.conversion_budget()
        with self.database.anonymous() as conn:
            row = conn.execute(
                """
                update public.media_originals
                set state = 'checking', updated_at = now(),
                    lease_owner = %(worker)s,
                    lease_expires_at = now() + make_interval(secs => %(lease)s)
                where id = (
                  select id from public.media_originals
                  where state = 'received'
                    and (next_attempt_at is null or next_attempt_at <= now())
                    and size_bytes <= %(budget)s
                  order by created_at
                  for update skip locked
                  limit 1
                )
                returning id
                """,
                {
                    "worker": self.policy.worker_id,
                    "lease": self.policy.lease_seconds,
                    "budget": budget,
                },
            ).fetchone()
            if row is None:
                (waiting,) = conn.execute(
                    """
                    select count(*) from public.media_originals
                    where state = 'received' and size_bytes > %s
                      and (next_attempt_at is null or next_attempt_at <= now())
                    """,
                    (budget,),
                ).fetchone()
                if waiting:
                    self._note(
                        "worker.storage_deferred",
                        count=waiting,
                        free_bytes=shutil.disk_usage(self.output_dir).free,
                    )
        if row is None:
            return None
        self._active.add(row[0])
        return row[0]

    def _take(self, state: str) -> uuid.UUID | None:
        """The oldest original in this state that is due, under this worker's
        lease, unless another worker's live lease holds it."""
        with self.database.anonymous() as conn:
            row = conn.execute(
                """
                update public.media_originals
                set lease_owner = %(worker)s,
                    lease_expires_at = now() + make_interval(secs => %(lease)s)
                where id = (
                  select id from public.media_originals
                  where state = %(state)s
                    and (next_attempt_at is null or next_attempt_at <= now())
                    and (lease_expires_at is null or lease_expires_at < now()
                         or lease_owner = %(worker)s)
                  order by updated_at
                  for update skip locked
                  limit 1
                )
                returning id
                """,
                {
                    "worker": self.policy.worker_id,
                    "lease": self.policy.lease_seconds,
                    "state": state,
                },
            ).fetchone()
        if row is None:
            return None
        self._active.add(row[0])
        return row[0]

    def _release(self, original_id: uuid.UUID, **fields) -> None:
        """Gives up the lease and sets these columns too."""
        self._active.discard(original_id)
        fields.update(lease_owner=None, lease_expires_at=None)
        columns = ", ".join(f"{name} = %({name})s" for name in fields)
        with self.database.anonymous() as conn:
            conn.execute(
                f"update public.media_originals set {columns} where id = %(id)s",
                {"id": original_id, **fields},
            )

    def _requeue(
        self, original_id: uuid.UUID, code: str, reason: str, *, counts: bool
    ) -> str:
        """Puts an original back in the queue, to be tried again later. When
        `counts`, the failure counts towards conversion_attempts and the last
        one fails it; running out of storage space never counts. The source
        is always kept, and any half-made output is deleted."""
        remove_tree(self.output_dir / str(original_id))
        self._progress.pop(original_id, None)
        self._active.discard(original_id)
        with self.database.anonymous() as conn:
            (failures,) = conn.execute(
                """
                update public.media_originals
                set state = 'received', updated_at = now(), progress = null,
                    failure_code = %s, reason = %s,
                    attempts = attempts + %s,
                    lease_owner = null, lease_expires_at = null
                where id = %s
                returning attempts
                """,
                (code, reason[:500], 1 if counts else 0, original_id),
            ).fetchone()
            if counts and failures >= self.policy.conversion_attempts:
                conn.execute(
                    """
                    update public.media_originals
                    set state = 'failed', next_attempt_at = null, reason = %s
                    where id = %s
                    """,
                    (
                        f"{reason} Gave up after {failures} attempts."[:500],
                        original_id,
                    ),
                )
                logger.error("original %s failed: %s (%s)", original_id, reason, code)
                return "failed"
            delay = (
                backoff_seconds(self.policy, failures)
                if counts
                else self.policy.storage_retry_seconds
            )
            conn.execute(
                """
                update public.media_originals
                set next_attempt_at = now() + make_interval(secs => %s)
                where id = %s
                """,
                (delay, original_id),
            )
        logger.warning(
            "original %s back in the queue for %s s: %s (%s)",
            original_id,
            delay,
            reason,
            code,
        )
        return "received"

    def _check_stop(self) -> None:
        if self.stop.is_set():
            raise Stopping()

    def _hand_back(self, original_id: uuid.UUID, state: str) -> str:
        """Gives an original back as it was when this worker took it, because
        the worker is stopping: no attempt counted, no wait, no lease, so the
        next worker takes it at once. A conversion starts again from the
        beginning, so its half-made output goes; a publish keeps its files
        and sends them again."""
        if state == "received":
            remove_tree(self.output_dir / str(original_id))
        self._progress.pop(original_id, None)
        self._active.discard(original_id)
        with self.database.anonymous() as conn:
            conn.execute(
                """
                update public.media_originals
                set state = %s, progress = null, next_attempt_at = null,
                    lease_owner = null, lease_expires_at = null
                where id = %s and lease_owner = %s
                """,
                (state, original_id, self.policy.worker_id),
            )
        audit.event("worker.handed_back", level=logging.WARNING, state=state)
        logger.warning(
            "original %s handed back while stopping: the next worker %s it",
            original_id,
            "converts" if state == "received" else "publishes",
        )
        return state

    def draining(self) -> bool:
        """Whether a deploy has asked this worker to take nothing new. Called
        between originals, when the worker holds none, so it also says so,
        with DRAINED_NAME, for the deploy to see."""
        if self.drain_dir is None:
            return False
        drained = self.drain_dir / DRAINED_NAME
        try:
            if (self.drain_dir / DRAIN_NAME).exists():
                if not drained.exists():
                    drained.touch()
                    logger.warning("draining: holding nothing, taking nothing new")
                return True
            if drained.exists():
                drained.unlink()
                logger.info("no longer draining")
        except OSError as error:
            logger.warning("drain files unreadable: %s", error)
        return False

    def _set(self, original_id: uuid.UUID, state: str, **fields) -> None:
        """Moves an original to a new state. Its progress starts again at 0
        in a stage that reports it, and is cleared in any other. A state
        outside the worker's hands gives up its lease."""
        fields["progress"] = 0 if state in ("converting", "publishing") else None
        if state not in LEASED:
            fields.setdefault("lease_owner", None)
            fields.setdefault("lease_expires_at", None)
            fields.setdefault("next_attempt_at", None)
            self._active.discard(original_id)
        self._progress.pop(original_id, None)
        columns = ", ".join(f"{name} = %({name})s" for name in fields)
        with self.database.anonymous() as conn:
            conn.execute(
                "update public.media_originals set state = %(state)s, "
                f"updated_at = now(), progress_at = now(), {columns} "
                "where id = %(id)s",
                {"id": original_id, "state": state, **fields},
            )

    def _hand_to_publishing(self, original_id: uuid.UUID) -> bool:
        """Moves a converted original to 'publishing', keeping its lease, but
        only while this worker still holds that lease, as heartbeat() requires.
        False when the lease was lost and the original put back."""
        self._progress.pop(original_id, None)
        with self.database.anonymous() as conn:
            moved = conn.execute(
                """
                update public.media_originals
                set state = 'publishing', updated_at = now(), progress_at = now(),
                    progress = 0, attempts = 0, failure_code = null, reason = null
                where id = %s and state = 'converting' and lease_owner = %s
                """,
                (original_id, self.policy.worker_id),
            ).rowcount
        return moved == 1

    def report(self, original_id: uuid.UUID, percent: int) -> None:
        """Writes how far converting or publishing has got, now and then.
        A failure to write it never stops the work."""
        now = self.clock()
        # The first call sets the baseline, so small steps are still written
        # every few seconds before the first big one.
        last, at = self._progress.setdefault(original_id, (0, now))
        if percent <= last or (
            percent - last < PROGRESS_STEP and now - at < PROGRESS_SECONDS
        ):
            return
        self._progress[original_id] = (percent, now)
        try:
            with self.database.anonymous() as conn:
                conn.execute(
                    """
                    update public.media_originals
                    set progress = %s, progress_at = now()
                    where id = %s and state in ('converting', 'publishing')
                    """,
                    (percent, original_id),
                )
        except Exception as error:  # The database, briefly away.
            logger.warning("progress of %s not saved: %s", original_id, error)

    def _run_then_read(
        self, command: list[str], cwd: Path, on_line: Callable[[str], None]
    ) -> subprocess.CompletedProcess:
        result = self.run(command, cwd=cwd, capture_output=True, text=True)
        for line in (result.stdout or "").splitlines():
            on_line(line)
        return result

    def purge_deleted(self) -> int:
        """Deletes the rows of editions an admin deleted, once their files
        are gone. See migration 0015."""
        with self.database.anonymous() as conn:
            return conn.execute("select public.purge_deleted_editions()").fetchone()[0]

    # --- One original -------------------------------------------------------

    def probe(self, source: Path) -> Probe:
        result = self.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                *ORIGINAL_INPUT,
                str(source),
            ],
            capture_output=True,
            text=True,
            timeout=300,
            env=TOOL_ENV,
        )
        try:
            data = json.loads(result.stdout or "{}")
        except ValueError:
            data = {}
        if result.returncode != 0 or not data.get("streams"):
            raise Refused("The file isn't a video VeloraUG can read.")
        return parse_probe(data)

    def convert(
        self,
        source: Path,
        out: Path,
        rungs: list[Rung],
        audio: bool,
        on_progress: Callable[[int], None] | None = None,
        duration_seconds: float = 0,
    ) -> None:
        error = "no message"

        def read(line: str) -> None:
            # FFmpeg writes a progress block about every half second. Raising
            # here hangs up on the converter, which then stops FFmpeg.
            self._check_stop()
            percent = progress_percent(line, duration_seconds)
            if percent is not None and on_progress is not None:
                on_progress(percent)

        for attempt in range(1, ATTEMPTS + 1):
            self._check_stop()
            remove_tree(out)
            out.mkdir(parents=True)
            result = self.stream(ffmpeg_command(source, rungs, audio), out, read)
            missing = [
                r.name for r in rungs if not (out / r.name / "index.m3u8").exists()
            ]
            if (
                result.returncode == 0
                and not missing
                and (out / "master.m3u8").exists()
            ):
                problem = self.make_download_files(out, rungs)
                if problem is None:
                    return
                error = problem
                logger.warning("conversion attempt %s failed: %s", attempt, error)
                continue
            error = last_line(result.stderr or "", source)
            if result.returncode == 0:
                error = f"No playlist for {', '.join(missing) or 'the master'}"
            logger.warning("conversion attempt %s failed: %s", attempt, error)
        raise ConversionFailed(f"Converting failed {ATTEMPTS} times: {error}")

    def make_download_files(self, out: Path, rungs: list[Rung]) -> str | None:
        """Each quality's chunks joined into one .mp4 that viewers download
        and keep. Copied, not converted again, so it takes seconds. Answers
        what went wrong, or None."""
        for rung in rungs:
            disk = shutil.disk_usage(out).free - MIN_FREE_BYTES
            if disk <= 0:
                raise ConversionFailed(
                    "Media conversion ran out of storage space.", INSUFFICIENT_STORAGE
                )
            limit = MAX_OUTPUT_BYTES - output_size(out)
            if limit <= 0:
                raise ConversionFailed(
                    "Media conversion exceeded its output limit.", OUTPUT_LIMIT
                )
            remaining = min(disk, limit)
            command = download_command(rung.name)
            command[-1:-1] = ["-fs", str(remaining)]
            result = self.run(
                command,
                cwd=out,
                capture_output=True,
                text=True,
                timeout=MAX_JOIN_SECONDS,
                env=TOOL_ENV,
            )
            made = out / rung.name / DOWNLOAD_FILE
            if result.returncode != 0 or not made.exists():
                line = (result.stderr or "").strip().splitlines()
                return f"Joining {rung.name} for download failed: " + (
                    line[-1] if line else "no message"
                )
            want = playlist_seconds((out / rung.name / "index.m3u8").read_text())
            got = measure_seconds(str(made), self.run)
            if not length_matches(got, want):
                return (
                    f"Joining {rung.name} for download made "
                    f"{got or 0:.0f} s of {want:.0f} s"
                )
        return None

    def process(self, original_id: uuid.UUID) -> str:
        """Takes one claimed original as far as it can go. Returns its state."""
        try:
            return self._process(original_id)
        except Stopping:
            return self._hand_back(original_id, "received")
        except DatabaseUnavailable:
            # The lease runs out and recover() puts it back.
            self._active.discard(original_id)
            raise
        except Exception as error:
            # Never let one film stop the worker. Anything not foreseen is
            # treated as transient, and fails the original after a few tries.
            logger.exception("original %s: unexpected error", original_id)
            return self._requeue(
                original_id,
                WORKER_IO,
                f"An unexpected error stopped the conversion ({type(error).__name__}).",
                counts=True,
            )

    def _process(self, original_id: uuid.UUID) -> str:
        source = self.upload_dir / str(original_id)
        if not source.is_file():
            # Only reached with the media folders checked (storage_problem),
            # so the file really is gone, not just its volume.
            audit.event("upload.failed", reason="missing_source")
            self._set(
                original_id,
                "failed",
                reason="The uploaded file is missing.",
                failure_code=MISSING_SOURCE,
            )
            return "failed"
        try:
            probe = self.probe(source)
        except Refused as refusal:
            # FFprobe read the file and it can't be a movie. Nothing can come
            # of it, so it isn't kept. This is the only refusal: before 0022
            # a converter that was briefly away also refused, and deleted,
            # the upload.
            audit.event("upload.refused", reason="probe_refused")
            self._set(original_id, "refused", reason=str(refusal), failure_code=None)
            source.unlink(missing_ok=True)
            source.with_name(source.name + ".info").unlink(missing_ok=True)
            logger.info("original %s refused: %s", original_id, refusal)
            return "refused"
        except subprocess.TimeoutExpired:
            audit.event("upload.failed", reason="conversion_failed")
            self._set(
                original_id,
                "failed",
                reason="Checking the file took too long.",
                failure_code=PROBE_TIMEOUT,
            )
            return "failed"
        except ConversionFailed as failure:
            if self.stop.is_set():
                # The converter is being stopped by the same deploy.
                return self._hand_back(original_id, "received")
            return self._requeue(
                original_id,
                failure.code if failure.code in TRANSIENT else CONVERTER_UNAVAILABLE,
                "The file couldn't be checked yet: the converter wasn't available.",
                counts=True,
            )
        except OSError as error:
            return self._requeue(
                original_id,
                WORKER_IO,
                f"The file couldn't be checked yet ({type(error).__name__}).",
                counts=True,
            )

        rungs = ladder(probe)
        self._set(
            original_id,
            "converting",
            width=probe.width,
            height=probe.height,
            duration_seconds=probe.duration_seconds,
            video_codec=probe.video_codec,
            audio_codec=probe.audio_codec,
            credit_hints=probe.credit_hints,
            reason=None,
        )
        logger.info(
            "original %s: %s×%s %s/%s, %.0f s, %s, making %s",
            original_id,
            probe.width,
            probe.height,
            probe.video_codec,
            probe.audio_codec or "no sound",
            probe.duration_seconds,
            f"{probe.video_bps / 1e6:.1f} Mbit/s"
            if probe.video_bps
            else "bitrate unknown",
            ", ".join(r.name for r in rungs),
        )
        started = self.clock()
        try:
            self.convert(
                source,
                self.output_dir / str(original_id),
                rungs,
                bool(probe.audio_codec),
                on_progress=lambda percent: self.report(original_id, percent),
                duration_seconds=float(probe.duration_seconds),
            )
        except ConversionFailed as failure:
            if self.stop.is_set():
                # The converter is being stopped by the same deploy.
                return self._hand_back(original_id, "received")
            if failure.code == INSUFFICIENT_STORAGE:
                audit.event("worker.storage_deferred", count=1)
                return self._requeue(
                    original_id,
                    INSUFFICIENT_STORAGE,
                    "Waiting for storage space on the server to convert.",
                    counts=False,
                )
            if failure.code in TRANSIENT:
                return self._requeue(
                    original_id, failure.code, str(failure), counts=True
                )
            return self._fail(original_id, str(failure), failure.code)
        except subprocess.TimeoutExpired:
            return self._fail(original_id, "Media conversion timed out.", TIMEOUT)
        except OSError as error:
            if self.stop.is_set():
                return self._hand_back(original_id, "received")
            if error.errno == errno.ENOSPC:
                return self._requeue(
                    original_id,
                    INSUFFICIENT_STORAGE,
                    "Waiting for storage space on the server to convert.",
                    counts=False,
                )
            return self._requeue(
                original_id,
                WORKER_IO,
                f"Converting was interrupted ({type(error).__name__}).",
                counts=True,
            )
        elapsed = self.clock() - started
        if not self._hand_to_publishing(original_id):
            # The lease ran out mid-conversion (the database was away longer
            # than lease_seconds) and another worker put the original back.
            # It is converted again, and only that new lease publishes it, so
            # two workers never publish the same original. The output is left
            # alone: the next conversion clears it.
            self._active.discard(original_id)
            logger.warning(
                "original %s converted, but its lease was lost; not publishing",
                original_id,
            )
            return "received"
        logger.info(
            "original %s converted in %.0f s, %.2f s per second of film",
            original_id,
            elapsed,
            elapsed / probe.duration_seconds,
        )
        if self.publisher is None:
            return "publishing"
        return "ready" if self.try_publish(original_id) else "publishing"

    def _fail(self, original_id: uuid.UUID, reason: str, code: str) -> str:
        """A failure that trying again won't fix. The source is kept, so an
        admin can requeue it; the half-made output is deleted."""
        audit.event("upload.failed", reason="conversion_failed")
        remove_tree(self.output_dir / str(original_id))
        self._set(original_id, "failed", reason=reason[:500], failure_code=code)
        logger.error("original %s failed: %s (%s)", original_id, reason, code)
        return "failed"

    # --- Publishing and removing, from Step 7E -----------------------------

    def _attempt(self, original_id: uuid.UUID, action, what: str) -> bool:
        """Runs a publish or removal. A failure is tried again later, after
        a growing wait held in the database, so a restart keeps it.
        Publishing that fails publish_attempts times is marked 'failed', with
        its files kept. A removal is never given up: it is tried at most
        hourly, and failure_code shows it is stuck."""
        try:
            action(original_id)
        except Stopping:
            # Raised only between files sent, before anything is committed.
            self._hand_back(original_id, what)
            return False
        except DatabaseUnavailable:
            self._active.discard(original_id)
            raise
        except Exception as error:  # boto3, the network or the files
            message = f"{type(error).__name__}: {str(error)[:200]}"
            code = (
                REMOVE_FAILED
                if what == "removing"
                else VERIFICATION_FAILED
                if isinstance(error, PublishError)
                else PUBLISH_FAILED
            )
            self._active.discard(original_id)
            with self.database.anonymous() as conn:
                (failures,) = conn.execute(
                    """
                    update public.media_originals
                    set attempts = attempts + 1, failure_code = %s,
                        lease_owner = null, lease_expires_at = null
                    where id = %s
                    returning attempts
                    """,
                    (code, original_id),
                ).fetchone()
                logger.warning(
                    "%s %s failed (%s): %s", what, original_id, failures, message
                )
                limit = self.policy.publish_attempts
                if what == "publishing" and failures >= limit:
                    conn.execute(
                        """
                        update public.media_originals
                        set state = 'failed', updated_at = now(), progress = null,
                            next_attempt_at = null, reason = %s
                        where id = %s
                        """,
                        (
                            f"Publishing to R2 failed {limit} times: {message}"[:500],
                            original_id,
                        ),
                    )
                    return False
                conn.execute(
                    """
                    update public.media_originals
                    set next_attempt_at = now() + make_interval(secs => %s)
                    where id = %s
                    """,
                    (backoff_seconds(self.policy, failures), original_id),
                )
            return False
        fields = dict(attempts=0, next_attempt_at=None, failure_code=None)
        if what == "removing":
            # Removed rows can't be changed any more (row-level security).
            self._active.discard(original_id)
        else:
            self._release(original_id, **fields)
        return True

    def try_publish(self, original_id: uuid.UUID) -> bool:
        def publish(original: uuid.UUID) -> None:
            def progress(percent: int) -> None:
                # Heard after each file sent. Raising stops the rest, waits
                # for those under way, and commits nothing.
                self._check_stop()
                self.report(original, percent)

            self.publisher.publish(original, on_progress=progress)

        return self._attempt(original_id, publish, "publishing")

    def run_once(self) -> bool:
        """Does one piece of work. False when there was nothing to do.

        Work that frees disk goes first: removing a deleted draft, then
        publishing a converted original, whose local files go once it is in
        R2. Only then is a new original claimed, and only one that fits the
        disk. After cleanup_per_cycle removals and publishes in a row, one
        conversion is let through, so the queue keeps moving. A clean-up
        worker (Policy.converts False) never converts, so it has no limit."""
        problem = self.storage_problem()
        if problem is not None:
            logger.error("media folders not usable (%s); doing nothing", problem)
            self._note("worker.storage_unavailable", every=60, reason=problem)
            return False
        if self.stop.is_set() or self.draining():
            return False
        self._maybe_recover()
        self.sweep_finished_uploads()
        # Before claiming, so a deleted draft's upload is never converted.
        self.purge_deleted()
        if self.cleaner is not None:
            # Both workers may: a run is refused while another holds the
            # cleanup lock, and requests are taken with skip locked.
            self.cleaner.maybe_run_auto()
            self.cleaner.run_requests()
        converts = self.policy.converts
        if self.publisher is not None and (
            not converts or self._cleanup_streak < self.policy.cleanup_per_cycle
        ):
            original_id = self._take("removing")
            if original_id is not None:
                self._cleanup_streak += 1
                if self._attempt(original_id, self.publisher.remove, "removing"):
                    self.purge_deleted()
                return True
            original_id = self._take("publishing")
            if original_id is not None:
                self._cleanup_streak += 1
                self.try_publish(original_id)
                return True
        if not converts:
            return False
        self._cleanup_streak = 0
        original_id = self.claim()
        if original_id is not None:
            self.process(original_id)
            return True
        return False

    def capacity(self) -> dict:
        """What upload admission needs to know about the media disk.

        Free and total bytes: the smaller free of the upload and output
        folders, which are one volume in production. Then, for every upload
        in progress, the bytes it still owes: declared size less what its
        data file holds. One whose file hasn't changed, and that hasn't
        started, within reservation_idle_seconds counts as stale: it no
        longer holds space, and is left for abandoned-upload review."""
        uploads = shutil.disk_usage(self.upload_dir)
        output = shutil.disk_usage(self.output_dir)
        now = time.time()
        with self.database.anonymous() as conn:
            # Taken before the read, less a minute: an upload committed while
            # this runs is then counted twice (here and by the hook, as new),
            # never by neither. Over-counting only errs towards refusing.
            (sampled_at,) = conn.execute(
                "select clock_timestamp() - interval '60 seconds'"
            ).fetchone()
            rows = conn.execute(
                """
                select id, size_bytes, extract(epoch from created_at)
                from public.media_originals where state = 'uploading'
                """
            ).fetchall()
        found = dict(
            sampled_at=sampled_at,
            free_bytes=min(uploads.free, output.free),
            total_bytes=uploads.total,
            active_uploads=0,
            active_owed_bytes=0,
            stale_uploads=0,
            stale_owed_bytes=0,
        )
        for original_id, size, created in rows:
            data = self.upload_dir / str(original_id)
            try:
                stat = data.lstat()
                on_disk, touched = stat.st_size, stat.st_mtime
            except OSError:
                on_disk, touched = 0, 0.0
            owed = max(0, size - on_disk)
            idle = now - max(touched, float(created))
            kind = "active" if idle < self.policy.reservation_idle_seconds else "stale"
            found[f"{kind}_uploads"] += 1
            found[f"{kind}_owed_bytes"] += owed
        return found

    def write_capacity(self) -> dict:
        found = self.capacity()
        with self.database.anonymous() as conn:
            conn.execute(
                """
                insert into public.media_capacity
                  (id, sampled_at, free_bytes, total_bytes, active_uploads,
                   active_owed_bytes, stale_uploads, stale_owed_bytes, worker_id)
                values (1, %(sampled_at)s, %(free_bytes)s, %(total_bytes)s,
                        %(active_uploads)s, %(active_owed_bytes)s,
                        %(stale_uploads)s, %(stale_owed_bytes)s, %(worker)s)
                on conflict (id) do update set
                  sampled_at = excluded.sampled_at,
                  free_bytes = excluded.free_bytes,
                  total_bytes = excluded.total_bytes,
                  active_uploads = excluded.active_uploads,
                  active_owed_bytes = excluded.active_owed_bytes,
                  stale_uploads = excluded.stale_uploads,
                  stale_owed_bytes = excluded.stale_owed_bytes,
                  worker_id = excluded.worker_id
                """,
                {**found, "worker": self.policy.worker_id},
            )
            # An hourly sample, kept 30 days, for the dashboard's trend.
            conn.execute(
                """
                insert into public.media_capacity_history
                  (sampled_at, free_bytes, total_bytes)
                select now(), %s, %s
                where not exists (
                  select from public.media_capacity_history
                  where sampled_at > now() - interval '1 hour'
                )
                """,
                (found["free_bytes"], found["total_bytes"]),
            )
            conn.execute(
                "delete from public.media_capacity_history "
                "where sampled_at < now() - interval '30 days'"
            )
        return found

    def report_capacity(self) -> None:
        """Gauges, as audit events every minute. queue_age is the oldest
        original waiting to be converted, by when it arrived. Before 0022 it
        also counted publishing originals, by their last change, which made
        it read days when only a publish was stuck."""
        with self.database.anonymous() as conn:
            (seconds,) = conn.execute("""
                select coalesce(
                  extract(epoch from (now() - min(created_at))), 0
                )::bigint
                from public.media_originals
                where state in ('received', 'checking', 'converting')
            """).fetchone()
            counts = conn.execute("""
                select state, count(*),
                       coalesce(extract(epoch from now() - min(updated_at)), 0)::bigint
                from public.media_originals
                where state not in ('ready', 'removed', 'refused')
                group by state
            """).fetchall()
            (deferred,) = conn.execute("""
                select count(*) from public.media_originals
                where state = 'received' and next_attempt_at > now()
            """).fetchone()
        audit.event("worker.queue_age", seconds=max(0, seconds))
        for state, count, age in counts:
            audit.event("worker.state_count", state=state, count=count)
            if state in ("publishing", "removing"):
                audit.event("worker.state_age", state=state, seconds=max(0, age))
        audit.event("worker.deferred", count=deferred)
        problem = self.storage_problem()
        if problem is not None:
            # No snapshot either: it goes stale, and upload admission waits.
            audit.event("worker.storage_unavailable", reason=problem)
            return
        self.write_capacity()
        for directory in {self.output_dir, self.upload_dir}:
            usage = shutil.disk_usage(directory)
            audit.event(
                "worker.disk_headroom",
                free_bytes=usage.free,
                total_bytes=usage.total,
            )

    def check_alerts(self) -> list[str]:
        """The storage alerts, from what this worker sees. Runs even while
        the media volume is missing: that is one of the alerts."""
        if self.alerts is None:
            return []
        from app import media_alerts

        facts = media_alerts.gather(self.database, self, self.alerts.settings)
        return self.alerts.check(media_alerts.evaluate(facts, self.alerts.settings))

    def observe_capacity(self, stop: threading.Event) -> None:
        while not stop.is_set():
            try:
                self.report_capacity()
            except (DatabaseUnavailable, OSError):
                audit.event("worker.capacity_unavailable")
            try:
                self.check_alerts()
            except Exception:  # never stops the capacity report
                logger.exception("alerts not checked")
            self._maybe_preview()
            stop.wait(60)

    def _maybe_preview(self) -> None:
        """The cleanup dry run's summary for the dashboard, every ten
        minutes, while the media folders are usable."""
        now = self.clock()
        if self.cleaner is None or now - self._noted.get("preview", -1e18) < 600:
            return
        self._noted["preview"] = now
        if self.storage_problem() is not None:
            return
        try:
            self.cleaner.write_preview()
        except Exception:
            logger.exception("cleanup preview not written")

    def cycle(self, poll_seconds: float, failures: int) -> tuple[float, int]:
        """One turn of run_forever: how long to wait next, and the failures in
        a row so far. An unexpected error is logged and waited out, with a
        growing wait, rather than ending the worker: before 0022 Docker
        restarted it, and each restart began by putting work back."""
        try:
            return (0 if self.run_once() else poll_seconds), 0
        except DatabaseUnavailable as error:
            logger.warning("database unavailable (%s); waiting", error)
            return poll_seconds * 3, 0
        except Exception:
            failures += 1
            logger.exception("worker cycle failed (%s in a row)", failures)
            audit.event("worker.cycle_failed", level=logging.ERROR, count=failures)
            return min(300.0, poll_seconds * 2**failures), failures

    def run_forever(
        self, poll_seconds: float = 10, stop: threading.Event | None = None
    ) -> None:
        stop = stop or self.stop
        try:
            recovered = self.recover()
        except DatabaseUnavailable:
            recovered = 0
        if recovered:
            logger.info("put back %s interrupted original(s)", recovered)
        failures = 0
        while not stop.is_set():
            wait, failures = self.cycle(poll_seconds, failures)
            if wait:
                stop.wait(wait)
        logger.info("media worker stopped")


class WorkerSettings(MediaSettings):
    """VELORAUG_MEDIA_* environment variables, as for the hooks, plus where
    uploads arrive and where converted files go, and the Policy's values.
    See docs/operations/MEDIA_STORAGE_RUNBOOK.md for each."""

    upload_dir: Path = Path("/srv/uploads")
    output_dir: Path = Path("/srv/output")
    poll_seconds: float = 10
    worker_id: str | None = None
    lease_seconds: int = Field(300, ge=60, le=3600)
    conversion_attempts: int = Field(4, ge=1, le=20)
    publish_attempts: int = Field(6, ge=1, le=50)
    # Files sent to R2 at once while publishing. 1 sends one at a time.
    upload_workers: int = Field(UPLOAD_WORKERS, ge=1, le=MAX_CONNECTIONS)
    retry_base_seconds: int = Field(RETRY_SECONDS, ge=1, le=3600)
    retry_max_seconds: int = Field(3600, ge=60, le=86400)
    storage_retry_seconds: int = Field(300, ge=30, le=86400)
    output_ratio: float = Field(3.5, ge=1.0, le=20.0)
    conversion_reserve_bytes: int = Field(2 * 1024**3, ge=MIN_FREE_BYTES)
    cleanup_per_cycle: int = Field(5, ge=1, le=100)
    converts: bool = True
    reservation_idle_seconds: int = Field(24 * 3600, ge=600)
    root_marker: str | None = Field(None, pattern=r"^\.[A-Za-z0-9._-]{1,64}$")
    volume_id: str | None = Field(None, max_length=100)

    def policy(self) -> Policy:
        values = dict(
            lease_seconds=self.lease_seconds,
            conversion_attempts=self.conversion_attempts,
            publish_attempts=self.publish_attempts,
            retry_base_seconds=self.retry_base_seconds,
            retry_max_seconds=self.retry_max_seconds,
            storage_retry_seconds=self.storage_retry_seconds,
            output_ratio=self.output_ratio,
            conversion_reserve_bytes=self.conversion_reserve_bytes,
            cleanup_per_cycle=self.cleanup_per_cycle,
            converts=self.converts,
            reservation_idle_seconds=self.reservation_idle_seconds,
            root_marker=self.root_marker,
            volume_id=self.volume_id,
        )
        worker_id = self.worker_id or socket.gethostname()
        if not self.converts:
            # Both workers read media.env, so a WORKER_ID set there would name
            # them alike, and the clean-up worker's recover() at start-up would
            # put back the converting worker's live work as its own.
            worker_id = f"{worker_id[:92]}-cleanup"
        values["worker_id"] = worker_id[:100]
        return Policy(**values)


def main() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    audit.configure_logging()
    settings = WorkerSettings()
    r2 = R2Settings()
    # The loop, the heartbeat, the capacity snapshot, and routine cleanup's
    # lock alongside its work.
    database = Database(settings.database_url.get_secret_value(), max_size=4)
    database.open()
    publisher = None
    if r2.configured:
        store = R2Store(r2)
        publisher = Publisher(
            database,
            store,
            settings.upload_dir,
            settings.output_dir,
            upload_workers=settings.upload_workers,
        )
        logger.info(
            "media %s started, publishing to R2 bucket %s",
            "worker" if settings.converts else "clean-up worker (never converts)",
            r2.bucket,
        )
    elif not settings.converts:
        logger.warning(
            "media clean-up worker started without R2, so it has nothing to do"
        )
    else:
        logger.info(
            "media worker started. R2 isn't set up, so converted originals wait "
            "in 'publishing'"
        )
    from app import media_converter
    from app.media_alerts import Alerts, AlertSettings
    from app.media_cleanup import Cleaner, CleanupSettings

    alert_settings = AlertSettings()
    alerts = Alerts(database, alert_settings, "worker")
    logger.info(
        "alerts by email %s",
        "on" if alert_settings.email_ready else "off (alerts are logged only)",
    )

    cleanup = CleanupSettings().policy()
    cleaner = Cleaner(
        database, settings.upload_dir, settings.output_dir, cleanup, operator="worker"
    )
    logger.info(
        "cleanup %s; automatic categories: %s",
        "enabled" if cleanup.enabled else "disabled",
        ", ".join(cleanup.auto_categories) or "none",
    )

    # Docker stops a container with SIGTERM, then SIGKILL after the compose
    # file's stop_grace_period. SIGTERM sets this: a conversion in progress is
    # stopped within a second or so and handed back, a publish after the file
    # being sent, and the loop ends. Before this, SIGKILL cut both off, and
    # the original waited for its lease to run out.
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    worker = Worker(
        database,
        settings.upload_dir,
        settings.output_dir,
        publisher=publisher,
        run=media_converter.run,
        stream=media_converter.stream,
        policy=settings.policy(),
        cleaner=cleaner,
        alerts=alerts,
        stop=stop,
        drain_dir=DRAIN_DIR,
    )
    problem = worker.storage_problem()
    if problem is not None:
        logger.error(
            "media folders not usable at start-up (%s): waiting, touching nothing",
            problem,
        )
    helpers = [threading.Thread(target=worker.keep_leases, args=(stop,), daemon=True)]
    if settings.converts:
        # The gauges, alerts and cleanup preview once, from the converting
        # worker, not twice.
        helpers.append(
            threading.Thread(target=worker.observe_capacity, args=(stop,), daemon=True)
        )
    for helper in helpers:
        helper.start()
    try:
        worker.run_forever(settings.poll_seconds, stop)
    finally:
        stop.set()
        for helper in helpers:
            helper.join(timeout=5)
        database.close()


if __name__ == "__main__":
    # `python -m app.media_worker` runs this file as __main__, and main()'s
    # converter client then imports app.media_worker again: a second copy of
    # every class here. The worker's `except ConversionFailed` was this copy's
    # class, and what the converter raised was the other's, so it was never
    # caught: a converter restart, or the disk filling mid-conversion, read
    # as "an unexpected error" and counted against the film. Found by the
    # staging recovery tests. Running the imported copy's main() leaves one.
    import app.media_worker

    app.media_worker.main()
