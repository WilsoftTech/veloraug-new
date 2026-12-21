# ruff: noqa: F811 (the fixtures imported from the other media tests)
"""Brief Phase 11 scenarios that no other test covered on its own: a whole
upload from key to ready, the database failing at the final commit, and a
worker that dies while publishing. See docs/audits/MEDIA_TEST_COVERAGE.md
for where every scenario is tested.

On a real local Postgres, as veloraug_media; skipped without one. Files live
in temporary folders and R2 is an in-memory stand-in.
"""

import os
import subprocess
from contextlib import contextmanager
from pathlib import Path

import psycopg
import pytest

from app.db import DatabaseUnavailable
from app.media_hooks import Hooks
from app.media_publisher import Publisher
from app.media_worker import Policy, Worker
from app.playback import DOWNLOAD_FILE
from tests.db_support import needs_database
from tests.test_media_hooks import finished, key, pre_create  # noqa: F401
from tests.test_media_publisher import (  # noqa: F401 (fixtures)
    FakeBucket,
    converted,
    folders,
    media_database,
    movie,
    playlist,
    qualities_of,
    quiet_queue,
    state_of,
    waiting_original,
)
from tests.test_media_worker import FakeTools, probe_json

CHUNK_SECONDS = 18  # playlist() names 3 chunks of 6 s


class PublishableTools(FakeTools):
    """FFmpeg as far as the publisher can tell: whole fMP4 HLS per quality,
    and a master playlist naming each one."""

    def __call__(self, command, **kwargs):
        if command[0] == "ffmpeg" and "-var_stream_map" in command:
            self.ffmpeg_runs += 1
            out = Path(kwargs["cwd"])
            streams = command[command.index("-var_stream_map") + 1].split()
            master = ["#EXTM3U", "#EXT-X-VERSION:7"]
            for index, stream in enumerate(streams):
                name = stream.rsplit("name:", 1)[1]
                height = int(name[:-1])
                folder = out / name
                folder.mkdir()
                (folder / f"init_{index}.mp4").write_bytes(os.urandom(700))
                for n in range(3):
                    (folder / f"seg_{n:05d}.m4s").write_bytes(os.urandom(1000 + n))
                (folder / "index.m3u8").write_text(playlist(index))
                master += [
                    f"#EXT-X-STREAM-INF:BANDWIDTH={height * 2000},"
                    f"RESOLUTION={height * 16 // 9}x{height}",
                    f"{name}/index.m3u8",
                ]
            (out / "master.m3u8").write_text("\n".join(master) + "\n")
            return subprocess.CompletedProcess(command, 0, "", "")
        return super().__call__(command, **kwargs)


def lease_of(owner_url, original_id):
    with psycopg.connect(owner_url) as conn:
        return conn.execute(
            "select lease_owner, lease_expires_at > now(), attempts "
            "from public.media_originals where id = %s",
            (original_id,),
        ).fetchone()


# --- Scenario 1: upload to ready ---------------------------------------------


@needs_database
def test_an_upload_goes_from_its_key_to_ready_and_leaves_nothing_behind(
    owner_url, media_database, folders, key, quiet_queue
):
    uploads, output = folders
    item_id, text = key
    size = 5000

    # tusd asks before accepting it, writes it, then says it has finished.
    answer = Hooks(media_database).handle(pre_create(text, size=size))
    upload_id = answer["ChangeFileInfo"]["ID"]
    (uploads / upload_id).write_bytes(os.urandom(size))
    (uploads / f"{upload_id}.info").write_text("{}")
    Hooks(media_database).handle(finished(upload_id))
    assert state_of(owner_url, upload_id)[0] == "received"

    bucket = FakeBucket()
    worker = Worker(
        media_database,
        uploads,
        output,
        run=PublishableTools(probe_json(1280, 720), joined_seconds=str(CHUNK_SECONDS)),
        publisher=Publisher(media_database, bucket, uploads, output),
    )
    # Converted, then published straight away in the same turn.
    assert worker.run_once() is True
    assert worker.run_once() is False  # nothing left

    assert state_of(owner_url, upload_id) == ("ready", None)
    assert [h for h, *_ in qualities_of(owner_url, upload_id)] == [360, 480, 720]
    prefix = f"movies/{item_id}/{upload_id}"
    assert f"{prefix}/master.m3u8" in bucket.objects
    for quality in ("360p", "480p", "720p"):
        assert f"{prefix}/{quality}/{DOWNLOAD_FILE}" in bucket.objects
    # Published, so nothing of it stays on the media volume.
    assert list(uploads.iterdir()) == []
    assert list(output.iterdir()) == []
    # The key is spent.
    again = Hooks(media_database).handle(pre_create(text, size=size))
    assert again["HTTPResponse"]["StatusCode"] == 403


# --- Scenario 7: the database fails at the final commit ----------------------


class CommitFails:
    """The worker's database, except that the transaction which would make
    the original ready loses its connection once, at its end, as a commit
    that never reaches the server would. Everything in it rolls back."""

    def __init__(self, database):
        self.database = database
        self.failed = False

    class _Watch:
        def __init__(self, conn):
            self.conn, self.queries = conn, []

        def execute(self, query, *args, **kwargs):
            self.queries.append(str(query))
            return self.conn.execute(query, *args, **kwargs)

    @contextmanager
    def anonymous(self):
        with self.database.anonymous() as conn:
            watch = self._Watch(conn)
            yield watch
            if not self.failed and any("ready_at = now()" in q for q in watch.queries):
                self.failed = True
                raise psycopg.OperationalError("server closed the connection")


@needs_database
def test_a_commit_that_fails_leaves_the_film_publishing_with_its_files(
    owner_url, media_database, folders, movie, quiet_queue
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    bucket = FakeBucket()
    flaky = CommitFails(media_database)
    worker = Worker(
        media_database,
        uploads,
        output,
        publisher=Publisher(flaky, bucket, uploads, output),
        policy=Policy(worker_id="worker-a"),
    )

    with pytest.raises(DatabaseUnavailable):
        worker.run_once()

    assert flaky.failed
    # Nothing of the transaction stayed: not ready, no qualities recorded,
    # and no older original was put up for removal.
    assert state_of(owner_url, original_id)[0] == "publishing"
    assert qualities_of(owner_url, original_id) == []
    # Every local file is still there for the next try.
    assert (output / str(original_id) / "master.m3u8").is_file()
    assert (uploads / str(original_id)).is_file()
    sent = len(bucket.objects)
    assert sent == 2 * 6 + 1

    # The same worker tries again once the database is back.
    assert worker.run_once() is True
    assert state_of(owner_url, original_id) == ("ready", None)
    assert len(qualities_of(owner_url, original_id)) == 2
    assert len(bucket.objects) == sent  # sent again over themselves
    assert not (output / str(original_id)).exists()
    assert not (uploads / str(original_id)).exists()


# --- Scenario 17: a worker dies while publishing -----------------------------


@needs_database
def test_a_publish_cut_off_by_a_dead_worker_is_finished_by_another(
    owner_url, media_database, folders, movie, quiet_queue
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    out = output / str(original_id)
    bucket = FakeBucket()
    prefix = f"movies/{movie}/{original_id}"

    # Worker A takes the film and dies partway: two chunks are in R2, a third
    # was cut off half-sent, and no playlist went up.
    dead = Worker(
        media_database,
        uploads,
        output,
        publisher=Publisher(media_database, bucket, uploads, output),
        policy=Policy(worker_id="worker-a"),
    )
    assert dead._take("publishing") == original_id
    for name in ("seg_00000.m4s", "seg_00001.m4s"):
        bucket.put(f"{prefix}/360p/{name}", (out / "360p" / name).read_bytes())
    whole = (out / "360p" / "seg_00002.m4s").read_bytes()
    bucket.put(f"{prefix}/360p/seg_00002.m4s", whole[:100])
    assert not any(k.endswith(".m3u8") for k in bucket.objects)

    other = Worker(
        media_database,
        uploads,
        output,
        publisher=Publisher(media_database, bucket, uploads, output),
        policy=Policy(worker_id="worker-b"),
    )
    # While A's lease lasts, B leaves the film alone.
    assert other.run_once() is False
    assert state_of(owner_url, original_id)[0] == "publishing"
    assert lease_of(owner_url, original_id)[:2] == ("worker-a", True)

    # A never renews it, so it runs out.
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals "
            "set lease_expires_at = now() - interval '1 second' where id = %s",
            (original_id,),
        )
    assert other.run_once() is True

    assert state_of(owner_url, original_id) == ("ready", None)
    # The half-sent chunk was replaced by the whole one, and checked.
    assert bucket.objects[f"{prefix}/360p/seg_00002.m4s"][0] == whole
    assert len(bucket.objects) == 2 * 6 + 1
    assert bucket.order[-1] == f"{prefix}/master.m3u8"
    assert lease_of(owner_url, original_id) == (None, None, 0)
    assert not out.exists()
