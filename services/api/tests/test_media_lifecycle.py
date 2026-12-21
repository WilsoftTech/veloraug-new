# ruff: noqa: F811 (the fixtures imported from test_media_worker)
"""The media lifecycle from migration 0022: leases, persisted retries, failure
codes, storage deferral, the media-volume guard, and work that frees disk
going first. FFprobe, FFmpeg, the converter and R2 are faked; the database is
a real local Postgres, as veloraug_media. See docs/architecture/MEDIA_LIFECYCLE.md.
"""

import os
import runpy
import sys
import time
import types

import psycopg
import pytest

from app import media_converter, media_worker
from app.media_publisher import remove_tree
from app.media_worker import (
    INSUFFICIENT_STORAGE,
    OUTPUT_LIMIT,
    ConversionFailed,
    ConverterUnavailable,
    Policy,
    Worker,
    WorkerSettings,
    backoff_seconds,
    stream_process,
)
from tests.db_support import needs_database
from tests.test_media_worker import (  # noqa: F401 (fixtures)
    FakeTools,
    folders,
    media_database,
    new_original,
    quiet_queue,
    row,
)


def lifecycle(owner_url, original_id):
    with psycopg.connect(owner_url) as conn:
        return conn.execute(
            """
            select state, attempts, failure_code, next_attempt_at > now(),
                   lease_owner, reason
            from public.media_originals where id = %s
            """,
            (original_id,),
        ).fetchone()


def time_passes(owner_url, original_id):
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals "
            "set next_attempt_at = now() - interval '1 second' where id = %s",
            (original_id,),
        )


def set_state(owner_url, original_id, state, **columns):
    sets = ", ".join(f"{name} = %({name})s" for name in columns)
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            f"update public.media_originals set state = %(state)s"
            f"{', ' + sets if sets else ''} where id = %(id)s",
            {"id": original_id, "state": state, **columns},
        )


@pytest.fixture
def quiet_cleanup(owner_url, app_url):
    """No other test's publishing or removing original is waiting."""
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set state = 'failed' "
            "where state in ('publishing', 'removing')"
        )


class ConverterAway(FakeTools):
    """FFprobe through a converter that isn't there."""

    def __call__(self, command, **kwargs):
        if command[0] == "ffprobe":
            raise ConverterUnavailable()
        return super().__call__(command, **kwargs)


# --- No database ---------------------------------------------------------------


def test_backoff_grows_is_capped_and_jittered():
    policy = Policy(retry_base_seconds=60, retry_max_seconds=600)
    middle = lambda: 0.5  # noqa: E731
    assert [backoff_seconds(policy, n, middle) for n in (1, 2, 3, 4, 5, 9)] == [
        60,
        120,
        240,
        480,
        600,
        600,
    ]
    assert backoff_seconds(policy, 1, lambda: 0.0) == 48
    assert backoff_seconds(policy, 1, lambda: 0.999) == 71


def test_running_out_of_disk_is_not_called_an_output_limit(tmp_path, monkeypatch):
    # The production incident: under 1 GiB free read "exceeded its output
    # limit", and the film was failed for good.
    monkeypatch.setattr(
        media_worker.shutil,
        "disk_usage",
        lambda path: types.SimpleNamespace(free=0, total=1, used=1),
    )
    command = [sys.executable, "-c", "import time; time.sleep(30)"]
    started = time.monotonic()

    with pytest.raises(ConversionFailed) as failure:
        stream_process(command, tmp_path, lambda line: None)

    assert failure.value.code == INSUFFICIENT_STORAGE
    assert str(failure.value) == "Media conversion ran out of storage space."
    assert time.monotonic() - started < 20


def test_an_unreachable_converter_is_unavailable_not_a_bad_file(monkeypatch):
    def refuse(*args):
        raise ConnectionRefusedError("no socket")

    monkeypatch.setattr(
        media_converter, "socket", types.SimpleNamespace(AF_UNIX=1, socket=refuse)
    )

    with pytest.raises(ConverterUnavailable) as failure:
        media_converter.run(["ffprobe", "x"])

    assert failure.value.code == "converter_unavailable"
    assert "no socket" not in str(failure.value)


# runpy warns of exactly the two copies this test is about.
@pytest.mark.filterwarnings("ignore:'app.media_worker' found in sys.modules")
def test_run_as_a_module_the_worker_runs_from_the_imported_copy(monkeypatch):
    # The container runs `python -m app.media_worker`, which loads this file as
    # __main__, apart from app.media_worker, the copy the converter client
    # imports. The worker used to run from __main__, so the converter's
    # ConversionFailed, app.media_worker's, missed every handler: Ever Night
    # S2 E42 failed four times as "an unexpected error (ConversionFailed)",
    # FFmpeg's message lost. It must run from the one imported copy.
    runs = []
    monkeypatch.setattr(media_worker, "main", lambda: runs.append(True))

    as_main = runpy.run_module("app.media_worker", run_name="__main__")

    assert runs == [True]
    # Why: the __main__ copy's classes aren't the imported copy's.
    assert as_main["ConversionFailed"] is not media_worker.ConversionFailed


def test_the_converter_raises_the_errors_the_worker_catches():
    assert media_converter.ConversionFailed is media_worker.ConversionFailed
    assert media_converter.ConverterUnavailable is media_worker.ConverterUnavailable


def test_settings_build_the_policy_and_reject_a_marker_path(monkeypatch):
    monkeypatch.setenv(
        "VELORAUG_MEDIA_DATABASE_URL", "postgresql://veloraug_media:pw@db/x"
    )
    monkeypatch.setenv("VELORAUG_MEDIA_ROOT_MARKER", ".veloraug-media-volume")
    monkeypatch.setenv("VELORAUG_MEDIA_VOLUME_ID", "5092d0f3")
    monkeypatch.setenv("VELORAUG_MEDIA_WORKER_ID", "worker-a")
    policy = WorkerSettings().policy()
    assert (policy.root_marker, policy.volume_id, policy.worker_id) == (
        ".veloraug-media-volume",
        "5092d0f3",
        "worker-a",
    )
    assert policy.output_ratio == 3.5 and policy.conversion_attempts == 4

    monkeypatch.setenv("VELORAUG_MEDIA_ROOT_MARKER", "../../etc/passwd")
    with pytest.raises(ValueError):
        WorkerSettings()


def test_the_volume_guard_fails_closed(tmp_path):
    uploads, output = tmp_path / "uploads", tmp_path / "output"
    uploads.mkdir()
    policy = Policy(root_marker=".veloraug-media-volume", volume_id="vol-1")
    worker = Worker(None, uploads, output, policy=policy)

    assert worker.storage_problem() == "root_missing"
    output.mkdir()
    assert worker.storage_problem() == "marker_missing"
    for root in (uploads, output):
        (root / ".veloraug-media-volume").write_text("vol-2\n")
    assert worker.storage_problem() == "volume_mismatch"
    for root in (uploads, output):
        (root / ".veloraug-media-volume").write_text("vol-1\n")
    assert worker.storage_problem() is None
    # Without a marker set, a present folder is enough, as before.
    assert Worker(None, uploads, output).storage_problem() is None


def test_remove_tree_never_follows_a_symbolic_link(tmp_path):
    precious = tmp_path / "precious"
    precious.mkdir()
    (precious / "film.mp4").write_bytes(b"x")
    link = tmp_path / "output-id"
    try:
        link.symlink_to(precious, target_is_directory=True)
    except OSError:
        pytest.skip("this system can't make symbolic links")

    assert remove_tree(link) is False
    with pytest.raises(OSError):
        remove_tree(link, strict=True)
    assert (precious / "film.mp4").exists()


def test_one_failing_cycle_never_ends_the_worker(monkeypatch):
    worker = Worker(None, None, None)

    def broken():
        raise RuntimeError("surprise")

    monkeypatch.setattr(worker, "run_once", broken)

    assert worker.cycle(10, 0) == (20, 1)
    assert worker.cycle(10, 1) == (40, 2)
    assert worker.cycle(10, 8) == (300, 9)  # capped


# --- On a real Postgres ----------------------------------------------------------


@needs_database
def test_a_converter_that_is_away_never_refuses_or_deletes_the_upload(
    owner_url, media_database, folders, quiet_queue
):
    # Before 0022 this refused the film and deleted its only copy.
    uploads, output = folders
    original_id = new_original(owner_url, uploads)
    policy = Policy(conversion_attempts=3)
    worker = Worker(media_database, uploads, output, run=ConverterAway(), policy=policy)

    assert worker.run_once() is True
    state, attempts, code, waiting, lease, _ = lifecycle(owner_url, original_id)
    assert (state, attempts, code, waiting, lease) == (
        "received",
        1,
        "converter_unavailable",
        True,
        None,
    )
    assert (uploads / str(original_id)).exists()
    assert worker.run_once() is False  # waiting to retry

    for _ in range(2):
        time_passes(owner_url, original_id)
        worker.run_once()

    state, attempts, code, *_, reason = lifecycle(owner_url, original_id)
    assert (state, attempts, code) == ("failed", 3, "converter_unavailable")
    assert "Gave up after 3 attempts" in reason
    assert (uploads / str(original_id)).exists()  # kept, so it can be requeued


@needs_database
def test_running_out_of_disk_defers_without_counting_or_deleting(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)

    def full_disk(command, cwd, on_line):
        (cwd / "seg_00001.m4s").write_bytes(b"half")
        raise ConversionFailed(
            "Media conversion ran out of storage space.", INSUFFICIENT_STORAGE
        )

    worker = Worker(media_database, uploads, output, run=FakeTools(), stream=full_disk)

    assert worker.run_once() is True

    state, attempts, code, waiting, _, reason = lifecycle(owner_url, original_id)
    assert (state, attempts, code, waiting) == (
        "received",
        0,
        INSUFFICIENT_STORAGE,
        True,
    )
    assert reason == "Waiting for storage space on the server to convert."
    assert (uploads / str(original_id)).exists()
    assert not (output / str(original_id)).exists()


@needs_database
def test_a_real_output_limit_still_fails_and_keeps_the_source(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)

    def huge(command, cwd, on_line):
        raise ConversionFailed(
            "Media conversion exceeded its output limit.", OUTPUT_LIMIT
        )

    Worker(media_database, uploads, output, run=FakeTools(), stream=huge).run_once()

    assert lifecycle(owner_url, original_id)[:3] == ("failed", 0, OUTPUT_LIMIT)
    assert (uploads / str(original_id)).exists()


@needs_database
def test_nothing_is_claimed_without_room_and_smaller_films_go_first(
    owner_url, media_database, folders, quiet_queue, monkeypatch
):
    uploads, output = folders
    big = new_original(owner_url, uploads, size=10_000)
    small = new_original(owner_url, uploads, size=1_000)
    worker = Worker(media_database, uploads, output, run=FakeTools())

    monkeypatch.setattr(worker, "conversion_budget", lambda: 0)
    assert worker.run_once() is False
    assert row(owner_url, big)[0] == row(owner_url, small)[0] == "received"

    monkeypatch.setattr(worker, "conversion_budget", lambda: 5_000)
    assert worker.run_once() is True
    assert row(owner_url, small)[0] == "publishing"
    assert row(owner_url, big)[0] == "received"  # waits, never failed


@needs_database
def test_a_missing_media_volume_stops_everything_and_fails_nothing(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)
    # As if /mnt weren't mounted: the folder is there, its files aren't.
    (uploads / str(original_id)).unlink()
    policy = Policy(root_marker=".veloraug-media-volume")
    worker = Worker(media_database, uploads, output, run=FakeTools(), policy=policy)

    assert worker.run_once() is False
    assert row(owner_url, original_id)[0] == "received"  # not "failed: missing"

    for root in (uploads, output):
        (root / ".veloraug-media-volume").write_text("")
    (uploads / str(original_id)).write_bytes(b"x" * 1000)
    assert worker.run_once() is True
    assert row(owner_url, original_id)[0] == "publishing"


class RecordingPublisher:
    """Publishes and removes by changing the state only, recording the order."""

    def __init__(self, owner_url):
        self.owner_url = owner_url
        self.calls = []

    def publish(self, original_id, on_progress=None):
        self.calls.append(("publish", original_id))

    def remove(self, original_id):
        self.calls.append(("remove", original_id))
        set_state(self.owner_url, original_id, "removed")


@needs_database
def test_work_that_frees_disk_goes_first_but_cannot_stall_the_queue(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    waiting = new_original(owner_url, uploads)
    removals = [new_original(owner_url, uploads, state="removing") for _ in range(3)]
    publisher = RecordingPublisher(owner_url)
    worker = Worker(
        media_database,
        uploads,
        output,
        run=FakeTools(),
        publisher=publisher,
        policy=Policy(cleanup_per_cycle=2),
    )
    for _ in range(4):
        assert worker.run_once() is True

    done = [i for kind, i in publisher.calls if kind == "remove"]
    assert done[:2] == removals[:2]
    # The third turn let one conversion through, then cleanup resumed.
    assert row(owner_url, waiting)[0] == "publishing"
    assert done[2] == removals[2]


class PublishingPublisher(RecordingPublisher):
    """Also marks what it publishes ready, as the real one does."""

    def publish(self, original_id, on_progress=None):
        super().publish(original_id, on_progress)
        set_state(self.owner_url, original_id, "ready")


@needs_database
def test_a_clean_up_worker_removes_and_publishes_but_never_converts(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    waiting = new_original(owner_url, uploads)
    removals = [new_original(owner_url, uploads, state="removing") for _ in range(3)]
    converted = new_original(owner_url, uploads, state="publishing")
    publisher = PublishingPublisher(owner_url)
    tools = FakeTools()
    worker = Worker(
        media_database,
        uploads,
        output,
        run=tools,
        publisher=publisher,
        # Below the removals waiting: a converting worker would let one
        # conversion through here. A clean-up worker has no such limit.
        policy=Policy(worker_id="cleanup", cleanup_per_cycle=1, converts=False),
    )
    for _ in range(4):
        assert worker.run_once() is True
    assert worker.run_once() is False  # nothing left it may do

    assert [i for kind, i in publisher.calls if kind == "remove"] == removals
    assert ("publish", converted) in publisher.calls
    assert row(owner_url, waiting)[0] == "received"
    assert tools.ffmpeg_runs == 0


@needs_database
def test_a_deletion_does_not_wait_for_a_conversion_in_progress(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    film = new_original(owner_url, uploads)
    converting = Worker(
        media_database, uploads, output, run=FakeTools(), policy=Policy(worker_id="a")
    )
    assert converting.claim() == film  # mid-conversion, under its lease
    deleted = new_original(owner_url, uploads, state="removing")
    publisher = RecordingPublisher(owner_url)
    cleanup = Worker(
        media_database,
        uploads,
        output,
        publisher=publisher,
        policy=Policy(worker_id="b", converts=False),
    )

    assert cleanup.run_once() is True
    assert publisher.calls == [("remove", deleted)]
    # The film it can't touch: still the other worker's, still checking.
    assert lifecycle(owner_url, film)[0::4] == ("checking", "a")
    assert cleanup.run_once() is False


def test_the_clean_up_worker_is_chosen_by_a_setting(monkeypatch):
    monkeypatch.setenv(
        "VELORAUG_MEDIA_DATABASE_URL", "postgresql://veloraug_media:pw@db/x"
    )
    monkeypatch.setenv("VELORAUG_MEDIA_WORKER_ID", "media")
    converting = WorkerSettings().policy()
    assert (converting.converts, converting.worker_id) == (True, "media")
    monkeypatch.setenv("VELORAUG_MEDIA_CONVERTS", "false")
    cleanup = WorkerSettings().policy()
    # Never the converting worker's name, even with one WORKER_ID for both.
    assert (cleanup.converts, cleanup.worker_id) == (False, "media-cleanup")


@needs_database
def test_a_lost_lease_is_never_published_by_the_worker_that_lost_it(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    film = new_original(owner_url, uploads)
    cleanup = Worker(
        media_database,
        uploads,
        output,
        policy=Policy(worker_id="b", converts=False, recover_seconds=0),
    )

    class LeaseLostMidConversion(FakeTools):
        """The database was away longer than the lease while FFmpeg ran, and
        the clean-up worker put the film back."""

        def __call__(self, command, **kwargs):
            if command[0] == "ffmpeg" and "-var_stream_map" in command:
                with psycopg.connect(owner_url) as conn:
                    conn.execute(
                        "update public.media_originals set lease_expires_at = "
                        "now() - interval '1 second' where id = %s",
                        (film,),
                    )
                cleanup._maybe_recover()
            return super().__call__(command, **kwargs)

    publisher = RecordingPublisher(owner_url)
    converting = Worker(
        media_database,
        uploads,
        output,
        run=LeaseLostMidConversion(),
        publisher=publisher,
        policy=Policy(worker_id="a"),
    )
    assert converting.claim() == film

    assert converting.process(film) == "received"
    assert publisher.calls == []
    assert lifecycle(owner_url, film)[0::4] == ("received", None)
    assert converting.heartbeat() == 0


@needs_database
def test_a_live_lease_is_never_taken_or_recovered(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    other = new_original(owner_url, uploads)
    set_state(
        owner_url,
        other,
        "converting",
        lease_owner="worker-b",
        lease_expires_at=None,
    )
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set lease_expires_at = now() + "
            "interval '5 minutes' where id = %s",
            (other,),
        )
    me = Worker(media_database, uploads, output, policy=Policy(worker_id="worker-a"))

    assert me.recover() == 0
    assert row(owner_url, other)[0] == "converting"

    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set lease_expires_at = now() - "
            "interval '1 second' where id = %s",
            (other,),
        )
    assert me.recover() == 1
    assert lifecycle(owner_url, other)[0::4] == ("received", None)


@needs_database
def test_two_workers_never_publish_the_same_original(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads, state="publishing")
    first = Worker(media_database, uploads, output, policy=Policy(worker_id="a"))
    second = Worker(media_database, uploads, output, policy=Policy(worker_id="b"))

    assert first._take("publishing") == original_id
    assert second._take("publishing") is None
    assert first.heartbeat() == 1
    assert second.heartbeat() == 0


@needs_database
def test_a_complete_upload_is_found_by_its_size_as_tusd_v2_writes_it(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    complete = new_original(owner_url, uploads, "uploading", 500, age_seconds=600)
    growing = new_original(owner_url, uploads, "uploading", 500, age_seconds=600)
    for original_id in (complete, growing):
        # tusd v2's file store leaves Offset at 0.
        (uploads / f"{original_id}.info").write_text('{"Offset": 0}')
    old = time.time() - 3600
    os.utime(uploads / str(complete), (old, old))

    assert Worker(media_database, uploads, output).sweep_finished_uploads() == 1
    assert row(owner_url, complete)[0] == "received"
    assert row(owner_url, growing)[0] == "uploading"  # written just now


@needs_database
def test_every_state_change_is_recorded(
    owner_url, media_database, folders, quiet_queue
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)

    Worker(media_database, uploads, output, run=FakeTools()).run_once()

    with psycopg.connect(owner_url) as conn:
        history = conn.execute(
            """
            select from_state, to_state from public.media_original_events
            where original_id = %s order by id
            """,
            (original_id,),
        ).fetchall()
    assert history == [
        (None, "received"),
        ("received", "checking"),
        ("checking", "converting"),
        ("converting", "publishing"),
    ]
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        media_database_insert_event(original_id)


def media_database_insert_event(original_id):
    from tests.db_support import url_for
    from tests.test_media_worker import MEDIA_PASSWORD

    with psycopg.connect(url_for("veloraug_media", MEDIA_PASSWORD)) as conn:
        conn.execute(
            "insert into public.media_original_events (original_id, to_state) "
            "values (%s, 'ready')",
            (original_id,),
        )


@needs_database
def test_an_existing_queued_original_from_before_0022_is_processed(
    owner_url, media_database, folders, quiet_queue
):
    # Rows the old worker left: no lease, no attempts, no failure code.
    uploads, output = folders
    original_id = new_original(owner_url, uploads, state="converting")

    worker = Worker(media_database, uploads, output, run=FakeTools())
    assert worker.recover() == 1
    assert worker.run_once() is True
    assert row(owner_url, original_id)[0] == "publishing"


# --- The dry-run storage report and requeueing, app/media_ops.py ---------------


@needs_database
def test_the_storage_report_classifies_every_entry_and_deletes_nothing(
    owner_url, media_database, folders, quiet_queue
):
    from app.media_ops import inventory, summary

    uploads, output = folders
    queued = new_original(owner_url, uploads)
    published = new_original(owner_url, uploads, state="publishing")
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set state = 'ready', ready_at = now() "
            "where id = %s",
            (published,),
        )
    stale = new_original(owner_url, uploads)
    (output / str(stale)).mkdir()
    (output / str(stale) / "seg_00001.m4s").write_bytes(b"x" * 300)
    partial = new_original(owner_url, uploads, state="uploading")
    old = time.time() - 48 * 3600
    os.utime(uploads / str(partial), (old, old))
    # Idle counts from the later of the file's last change and the upload's
    # start, so the upload must be old too.
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set created_at = now() - "
            "interval '48 hours' where id = %s",
            (partial,),
        )
    (uploads / "notes.txt").write_text("not ours")
    orphan = "0b6f9c5e-1d1a-4c7e-9a49-0a3f0c3c1a11"
    (uploads / orphan).write_bytes(b"y" * 50)
    (uploads / ".veloraug-media-volume").write_text("")
    before = sorted(p.name for p in uploads.iterdir())

    found = inventory(media_database, uploads, output)
    entries = {(e.folder, e.name): e for e in found}

    def verdict(folder, name):
        return entries[(folder, str(name))].verdict

    assert verdict("uploads", queued) == "excluded"
    assert verdict("uploads", published) == "eligible"
    assert entries[("uploads", str(published))].bytes == 1000
    assert verdict("uploads", stale) == "excluded"  # its source is still queued
    assert verdict("output", stale) == "eligible"
    assert entries[("output", str(stale))].bytes == 300
    assert verdict("uploads", partial) == "review"
    assert verdict("uploads", "notes.txt") == "review"
    assert entries[("uploads", orphan)].reason.startswith("no database record")
    assert ("uploads", ".veloraug-media-volume") not in entries
    assert summary(found)["bytes_by_verdict"]["eligible"] == 1300
    assert sorted(p.name for p in uploads.iterdir()) == before  # nothing deleted


@needs_database
def test_requeue_takes_only_failed_originals_with_a_complete_source(
    owner_url, media_database, folders, quiet_queue
):
    from app.media_ops import requeue, requeue_candidates

    uploads, output = folders
    incident = "Media conversion exceeded its output limit."
    whole = new_original(owner_url, uploads)
    cut = new_original(owner_url, uploads)
    gone = new_original(owner_url, uploads)
    other = new_original(owner_url, uploads)
    for original_id in (whole, cut, gone):
        set_state(owner_url, original_id, "failed", reason=incident)
    set_state(owner_url, other, "failed", reason="Converting failed 3 times: x")
    (uploads / str(cut)).write_bytes(b"x" * 10)
    (uploads / str(gone)).unlink()

    found = requeue_candidates(media_database, uploads, code=None, reason=incident)

    assert [i for i, *_ in found] == [whole]
    assert row(owner_url, whole)[0] == "failed"  # listing changes nothing
    assert requeue(media_database, [whole]) == 1
    assert lifecycle(owner_url, whole)[:3] == ("received", 0, None)
    assert [row(owner_url, i)[0] for i in (cut, gone, other)] == ["failed"] * 3


@needs_database
def test_the_storage_report_can_be_read_as_json(
    owner_url, media_database, folders, quiet_queue, monkeypatch, capsys
):
    # Found by the staging recovery tests: sum() over bigint is numeric in
    # Postgres, which json.dumps refused, so report --json always crashed.
    import json

    from app.media_ops import main
    from tests.db_support import url_for
    from tests.test_media_worker import MEDIA_PASSWORD

    uploads, output = folders
    new_original(owner_url, uploads, size=1234)
    monkeypatch.setenv(
        "VELORAUG_MEDIA_DATABASE_URL", url_for("veloraug_media", MEDIA_PASSWORD)
    )
    monkeypatch.setenv("VELORAUG_MEDIA_UPLOAD_DIR", str(uploads))
    monkeypatch.setenv("VELORAUG_MEDIA_OUTPUT_DIR", str(output))

    assert main(["report", "--json", "--entries"]) == 0

    report = json.loads(capsys.readouterr().out)
    received = [row for row in report["queue"] if row[0] == "received"]
    assert received and received[0][3] >= 1234
    assert [e["category"] for e in report["entries"]] == ["needed"]
