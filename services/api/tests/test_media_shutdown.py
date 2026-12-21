# ruff: noqa: F811 (the fixtures imported from the other media tests)
"""Safer deploys (remediation plan Phase 1 item 6): a worker that is stopped
mid-work hands it back at once, uncounted, and a worker that is drained
finishes what it holds and takes nothing new. Also the converter's side of a
hang-up, and infra/media_activity.py, which deploy.sh asks before restarting.

The database tests run on a real local Postgres, as veloraug_media; skipped
without one. Files are in temporary folders; R2 is an in-memory stand-in.
"""

import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import psycopg
import pytest

from app import media_converter, media_worker
from app.media_publisher import Publisher
from app.media_worker import (
    DRAIN_NAME,
    DRAINED_NAME,
    ConverterUnavailable,
    Policy,
    Stopping,
    Worker,
    stream_process,
)
from tests.db_support import needs_database, url_for
from tests.test_media_publisher import (  # noqa: F401 (fixtures)
    FakeBucket,
    converted,
    movie,
    waiting_original,
)
from tests.test_media_worker import (  # noqa: F401 (fixtures)
    MEDIA_PASSWORD,
    FakeTools,
    folders,
    media_database,
    new_original,
    probe_json,
    quiet_queue,
)

ACTIVITY = Path(__file__).resolve().parents[3] / "infra" / "media_activity.py"
# A child that writes progress lines until it is stopped, as FFmpeg does.
FFMPEG_LIKE = [
    sys.executable,
    "-c",
    "import time\nwhile True:\n print('out_time_us=1', flush=True)\n time.sleep(0.05)",
]


def queue_row(owner_url, original_id):
    with psycopg.connect(owner_url) as conn:
        return conn.execute(
            """
            select state, attempts, next_attempt_at, lease_owner, failure_code
            from public.media_originals where id = %s
            """,
            (original_id,),
        ).fetchone()


def handed_back(state):
    """As the worker found it: nothing counted, nothing to wait for, no lease."""
    return (state, 0, None, None, None)


# --- Stopped mid-conversion --------------------------------------------------


@needs_database
def test_a_conversion_cut_off_by_a_stop_is_handed_back_uncounted(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)
    runs = []

    def stream(command, cwd, on_line):
        runs.append(command)
        (Path(cwd) / "360p").mkdir()
        (Path(cwd) / "360p" / "seg_00000.m4s").write_bytes(b"half a film")
        on_line("out_time_us=1000000")
        worker.stop.set()  # Docker's SIGTERM, from a deploy
        on_line("out_time_us=2000000")
        raise AssertionError("the conversion went on after the stop")

    worker = Worker(
        media_database,
        uploads,
        output,
        run=FakeTools(probe_json(1280, 720)),
        stream=stream,
        policy=Policy(worker_id="worker-old"),
    )

    assert worker.run_once() is True
    assert len(runs) == 1  # not tried again
    assert queue_row(owner_url, original_id) == handed_back("received")
    assert not (output / str(original_id)).exists()  # half-made output gone
    assert (uploads / str(original_id)).is_file()  # the upload kept
    # Stopping, it takes nothing more.
    assert worker.run_once() is False

    # The replacement takes it straight away, with no lease to wait out.
    new = Worker(
        media_database,
        uploads,
        output,
        run=FakeTools(probe_json(1280, 720)),
        policy=Policy(worker_id="worker-new"),
    )
    assert new.run_once() is True
    assert queue_row(owner_url, original_id)[:2] == ("publishing", 0)


@needs_database
def test_a_converter_stopped_by_the_same_deploy_is_not_the_films_fault(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)

    def stream(command, cwd, on_line):
        # Deploys stop the converter too. If it goes first, the worker sees
        # it vanish: before, that counted an attempt and waited a back-off.
        worker.stop.set()
        raise ConverterUnavailable()

    worker = Worker(
        media_database,
        uploads,
        output,
        run=FakeTools(probe_json(1280, 720)),
        stream=stream,
    )

    assert worker.run_once() is True
    assert queue_row(owner_url, original_id) == handed_back("received")


# --- Stopped mid-publish -----------------------------------------------------


class StopAfter(FakeBucket):
    """R2, while the worker is told to stop after `count` files are sent."""

    def __init__(self, count, stop):
        super().__init__()
        self.count, self.stop = count, stop

    def upload(self, *args, **kwargs):
        super().upload(*args, **kwargs)
        if len(self.objects) >= self.count:
            self.stop.set()


@needs_database
@pytest.mark.parametrize("workers", [1, 4])
def test_a_publish_cut_off_by_a_stop_is_handed_back_with_its_files(
    owner_url, media_database, folders, movie, quiet_queue, workers
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    out = output / str(original_id)
    files = sorted(p for p in out.rglob("*") if p.is_file())
    worker = Worker(media_database, uploads, output, policy=Policy(worker_id="old"))
    bucket = StopAfter(3, worker.stop)
    worker.publisher = Publisher(
        media_database, bucket, uploads, output, upload_workers=workers
    )

    assert worker.run_once() is True

    assert queue_row(owner_url, original_id) == handed_back("publishing")
    # It stopped at the next file: one at a time, right there; in parallel,
    # once what the pool had under way was done. No playlist went up either
    # way, so nothing can play half a film.
    if workers == 1:
        assert len(bucket.objects) == 3
    assert not any(key.endswith(".m3u8") for key in bucket.objects)
    # Every local file is kept for the next worker.
    assert sorted(p for p in out.rglob("*") if p.is_file()) == files
    assert (uploads / str(original_id)).is_file()

    new = Worker(
        media_database,
        uploads,
        output,
        publisher=Publisher(media_database, bucket, uploads, output),
        policy=Policy(worker_id="new"),
    )
    assert new.run_once() is True
    assert queue_row(owner_url, original_id)[:2] == ("ready", 0)
    assert not out.exists()


def test_a_stop_ends_ffmpeg_and_is_raised(tmp_path):
    # Without the converter: the worker's own stream_process, as in tests and
    # inside the converter. The child must be gone, or wait() never returns.
    started = time.monotonic()

    def on_line(line):
        raise Stopping()

    with pytest.raises(Stopping):
        stream_process(FFMPEG_LIKE, tmp_path, on_line)

    assert time.monotonic() - started < 10


@pytest.mark.skipif(os.name != "posix", reason="Windows can't delete a busy folder")
def test_a_folder_deleted_under_ffmpeg_stops_it(tmp_path):
    # Seen in the Docker smoke test: the worker hands a conversion back and
    # deletes its folder while the converter is still watching it. The watch
    # crashed, leaving no time or stall limit; now it stops the child.
    folder = tmp_path / "out"
    folder.mkdir()
    started = time.monotonic()

    def on_line(line):
        if folder.exists() and time.monotonic() - started > 0.5:
            folder.rmdir()

    with pytest.raises(media_worker.ConversionFailed) as failure:
        stream_process(FFMPEG_LIKE, folder, on_line)

    assert failure.value.code == media_worker.CONVERTER_IO
    assert time.monotonic() - started < 10


def test_the_converter_ends_quietly_when_the_worker_hangs_up(tmp_path, monkeypatch):
    # The worker closes the socket when it stops. Writing the next progress
    # line then fails, stream_process kills FFmpeg and re-raises; the
    # converter has no one to answer, so it answers no one.
    def hung_up(command, cwd, on_line):
        raise BrokenPipeError(32, "Broken pipe")

    monkeypatch.setattr(media_converter, "stream_process", hung_up)
    ours, theirs = socket.socketpair()
    with ours, theirs:
        theirs.sendall(
            json.dumps([["ffmpeg", "-i", "x"], str(tmp_path), None, True]).encode()
            + b"\n"
        )
        media_converter.Handler(ours, None, None)
        ours.shutdown(socket.SHUT_WR)
        assert theirs.recv(100) == b""


# --- Draining ----------------------------------------------------------------


@needs_database
def test_a_drained_worker_takes_nothing_new_and_says_so(
    owner_url, media_database, folders, quiet_queue, tmp_path
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)
    drain = tmp_path / "drain"
    drain.mkdir()
    worker = Worker(
        media_database,
        uploads,
        output,
        run=FakeTools(probe_json(1280, 720)),
        drain_dir=drain,
    )

    (drain / DRAIN_NAME).touch()
    assert worker.run_once() is False
    assert (drain / DRAINED_NAME).exists()
    assert queue_row(owner_url, original_id)[0] == "received"

    # The deploy gave up waiting and took the request back.
    (drain / DRAIN_NAME).unlink()
    assert worker.run_once() is True
    assert not (drain / DRAINED_NAME).exists()
    assert queue_row(owner_url, original_id)[0] == "publishing"


@needs_database
def test_a_worker_drained_mid_film_finishes_it_first(
    owner_url, media_database, folders, quiet_queue, tmp_path
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)
    waiting = new_original(owner_url, uploads)
    drain = tmp_path / "drain"
    drain.mkdir()

    class DrainedMidway(FakeTools):
        def __call__(self, command, **kwargs):
            if command[0] == "ffmpeg" and "-var_stream_map" in command:
                (drain / DRAIN_NAME).touch()  # deploy.sh --media-wait
            return super().__call__(command, **kwargs)

    worker = Worker(
        media_database,
        uploads,
        output,
        run=DrainedMidway(probe_json(1280, 720)),
        drain_dir=drain,
    )

    assert worker.run_once() is True
    assert queue_row(owner_url, original_id)[:2] == ("publishing", 0)
    assert not (drain / DRAINED_NAME).exists()  # not idle until it says so
    assert worker.run_once() is False
    assert (drain / DRAINED_NAME).exists()
    assert queue_row(owner_url, waiting)[0] == "received"


def test_draining_is_off_without_a_folder(tmp_path):
    worker = Worker(None, tmp_path, tmp_path)
    assert worker.draining() is False
    assert media_worker.DRAIN_DIR == Path("/tmp")


# --- What deploy.sh asks first -----------------------------------------------


def activity(url):
    return subprocess.run(
        [sys.executable, "-B", str(ACTIVITY)],
        env={**os.environ, "VELORAUG_MEDIA_DATABASE_URL": url},
        capture_output=True,
        text=True,
        timeout=60,
    )


@needs_database
def test_deploy_is_told_what_the_worker_holds(
    owner_url, media_database, folders, quiet_queue
):
    uploads, _ = folders
    url = url_for("veloraug_media", MEDIA_PASSWORD)
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set lease_expires_at = null "
            "where lease_expires_at is not null"
        )
    idle = activity(url)
    assert (idle.returncode, idle.stdout) == (0, "The media worker holds nothing.\n")

    original_id = new_original(owner_url, uploads, state="converting")
    expired = new_original(owner_url, uploads, state="publishing")
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            """
            update public.media_originals
            set lease_owner = 'w', progress = 42, updated_at = now(),
                lease_expires_at = now() + interval '5 minutes'
            where id = %s
            """,
            (original_id,),
        )
        conn.execute(
            "update public.media_originals set lease_owner = 'gone', "
            "lease_expires_at = now() - interval '1 minute' where id = %s",
            (expired,),
        )

    busy = activity(url)
    assert busy.returncode == 3
    short = str(original_id)[:8]
    assert busy.stdout == f"converting 42%: original {short}, for 0 min\n"


def test_deploy_is_told_when_the_queue_cant_be_read():
    failed = activity("postgresql://nobody:wrong@127.0.0.1:1/none")
    assert failed.returncode == 1
    assert failed.stdout.startswith("Couldn't read the media queue (")
    assert "wrong" not in failed.stdout + failed.stderr


# runpy warns that it is re-running a module already imported: that is the
# production start-up this test copies.
@pytest.mark.filterwarnings("ignore:'app.media_worker' found in sys.modules")
def test_run_as_a_module_the_worker_has_one_copy_of_its_classes(monkeypatch):
    # The production command is `python -m app.media_worker`. Run that way,
    # the file is __main__ and the converter client imports app.media_worker
    # again; the worker must run the imported copy, or its exception classes
    # differ from the converter client's and its handlers miss them.
    import runpy

    ran = []
    monkeypatch.setattr(media_worker, "main", lambda: ran.append(True))

    runpy.run_module("app.media_worker", run_name="__main__")

    assert ran == [True]
    assert media_converter.ConversionFailed is media_worker.ConversionFailed
