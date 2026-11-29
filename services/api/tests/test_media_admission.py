# ruff: noqa: F811 (the fixtures imported from other test modules)
"""Milestone 3: disk-aware upload admission. decide() is tested on its own;
the hook, the advisory lock and the worker's capacity snapshot run on a real
local Postgres, as veloraug_media. See app/media_admission.py.
"""

import os
import threading
import time
import uuid

import psycopg
import pytest

from app import media_admission
from app.db import Database
from app.media_admission import (
    FULL,
    GIB,
    PAUSED,
    AdmissionPolicy,
    AdmissionSettings,
    Snapshot,
    decide,
)
from app.media_hooks import Hooks
from app.media_worker import Policy, Worker
from scripts.upload_keys import grant_upload
from tests.db_support import needs_database, new_item, url_for
from tests.test_media_hooks import (
    MEDIA_PASSWORD,
    media_database,  # noqa: F401 (fixture)
    pre_create,
)

TB = 1000 * GIB


def snap(free, total=TB, **more):
    return Snapshot(
        age_seconds=more.pop("age", 60),
        free_bytes=free,
        total_bytes=total,
        active_uploads=more.pop("active", 0),
        active_owed_bytes=more.pop("owed", 0),
        **more,
    )


POLICY = AdmissionPolicy(mode="enforce")


# --- decide(), no database ----------------------------------------------------


def test_plenty_of_room_is_normal():
    decision = decide(POLICY, 2 * GIB, snap(600 * GIB), paused=False)

    assert (decision.admit, decision.level) == (True, "normal")
    # 600 - 2 - 2 x 3.5 workspace = 591 GiB left.
    assert decision.projected_free_bytes == 591 * GIB


def test_levels_follow_projected_use():
    # 1000 GiB disk: 591 free after this upload is 40.9% used.
    assert decide(POLICY, 2 * GIB, snap(290 * GIB), False).level == "warning"
    assert decide(POLICY, 2 * GIB, snap(190 * GIB), False).level == "restricted"
    full = decide(POLICY, 2 * GIB, snap(108 * GIB), False)
    assert (full.admit, full.status, full.message) == (False, 507, FULL)


def test_restricted_takes_only_small_files_a_few_at_a_time():
    room = snap(190 * GIB)
    assert decide(POLICY, 5 * GIB, room, False).reason == "storage_restricted"
    busy = snap(190 * GIB, active=2)
    assert decide(POLICY, 1 * GIB, busy, False).reason == "storage_restricted"
    assert decide(POLICY, 1 * GIB, snap(190 * GIB, active=1), False).admit


def test_the_reserve_holds_even_on_a_disk_that_isnt_90_percent_used():
    # 49.5% used, far from 90%, but 108 - 2 - 7 leaves 99 GiB: below reserve.
    small_disk = snap(108 * GIB, total=200 * GIB)
    decision = decide(POLICY, 2 * GIB, small_disk, False)
    assert decision.reason == "storage_full"


def test_uploads_still_owed_and_new_since_the_snapshot_count():
    room = snap(130 * GIB, owed=10 * GIB)
    assert decide(POLICY, 2 * GIB, room, False).admit  # 130-10-2-7 = 111
    more = snap(130 * GIB, owed=10 * GIB, new_uploads=1, new_declared_bytes=15 * GIB)
    assert decide(POLICY, 2 * GIB, more, False).reason == "storage_full"


def test_the_largest_waiting_conversion_needs_its_workspace():
    room = snap(150 * GIB, largest_queued_bytes=10 * GIB)  # 150-1-35 = 114
    assert decide(POLICY, 1 * GIB, room, False).admit
    room = snap(140 * GIB, largest_queued_bytes=10 * GIB)  # 140-1-35 = 104
    assert decide(POLICY, 1 * GIB, room, False).admit
    room = snap(135 * GIB, largest_queued_bytes=10 * GIB)  # 99
    assert not decide(POLICY, 1 * GIB, room, False).admit


def test_pause_stale_snapshot_and_too_many_uploads_refuse_with_503():
    assert decide(POLICY, 1, snap(600 * GIB), True).message == PAUSED
    assert decide(POLICY, 1, None, False).reason == "capacity_stale"
    assert decide(POLICY, 1, snap(600 * GIB, age=301), False).reason == (
        "capacity_stale"
    )
    busy = decide(POLICY, 1, snap(600 * GIB, active=20), False)
    assert (busy.reason, busy.status) == ("too_many_uploads", 503)


def test_settings_come_from_the_environment(monkeypatch):
    monkeypatch.setenv("VELORAUG_MEDIA_ADMISSION_MODE", "enforce")
    monkeypatch.setenv("VELORAUG_MEDIA_ADMISSION_RESERVE_BYTES", str(50 * GIB))
    policy = AdmissionSettings().policy()
    assert (policy.mode, policy.reserve_bytes) == ("enforce", 50 * GIB)
    assert AdmissionPolicy().mode == "observe"  # the default never refuses
    monkeypatch.setenv("VELORAUG_MEDIA_ADMISSION_MODE", "sometimes")
    with pytest.raises(ValueError):
        AdmissionSettings()


# --- The hook, on a real Postgres ---------------------------------------------


@pytest.fixture
def quiet_media(owner_url, app_url):
    """Nothing else uploading or waiting, no snapshot, not paused; and the
    same left behind, so other tests aren't refused."""

    def reset():
        with psycopg.connect(owner_url) as conn:
            conn.execute(
                "update public.media_originals set state = 'failed' where state in "
                "('uploading', 'received', 'checking', 'converting')"
            )
            conn.execute("delete from public.media_capacity")
            conn.execute(
                "update public.media_admission set paused = false, reason = null"
            )

    reset()
    yield
    reset()


def set_snapshot(owner_url, free, total=TB, age=0, active=0, owed=0):
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            """
            insert into public.media_capacity
              (id, sampled_at, free_bytes, total_bytes, active_uploads,
               active_owed_bytes)
            values (1, now() - make_interval(secs => %s), %s, %s, %s, %s)
            on conflict (id) do update set sampled_at = excluded.sampled_at,
              free_bytes = excluded.free_bytes, total_bytes = excluded.total_bytes,
              active_uploads = excluded.active_uploads,
              active_owed_bytes = excluded.active_owed_bytes
            """,
            (age, free, total, active, owed),
        )


def fresh_key(owner_url):
    with psycopg.connect(owner_url) as conn:
        item = new_item(conn)
        key, text = grant_upload(conn, item, "Kampala Films")
    return key.id, text


def key_used(owner_url, key_id):
    with psycopg.connect(owner_url) as conn:
        (used,) = conn.execute(
            "select used_at is not null from public.upload_keys where id = %s",
            (key_id,),
        ).fetchone()
    return used


@needs_database
def test_a_refused_upload_keeps_its_key_for_later(
    owner_url, media_database, quiet_media
):
    key_id, text = fresh_key(owner_url)
    set_snapshot(owner_url, free=105 * GIB)
    hooks = Hooks(media_database, admission=POLICY)

    answer = hooks.handle(pre_create(text, size=2 * GIB))

    assert answer["HTTPResponse"]["StatusCode"] == 507
    assert answer["HTTPResponse"]["Body"] == FULL + "\n"
    assert key_used(owner_url, key_id) is False  # the claim rolled back
    set_snapshot(owner_url, free=500 * GIB)
    assert "ChangeFileInfo" in hooks.handle(pre_create(text, size=2 * GIB))
    assert key_used(owner_url, key_id) is True


@needs_database
def test_a_bad_key_never_learns_about_storage(owner_url, media_database, quiet_media):
    set_snapshot(owner_url, free=1 * GIB)
    with psycopg.connect(owner_url) as conn:
        media_admission.set_paused(conn, True, "maintenance", "test")

    answer = Hooks(media_database, admission=POLICY).handle(pre_create("nope"))

    assert answer["HTTPResponse"]["StatusCode"] == 403


@needs_database
def test_simultaneous_uploads_never_overcommit_the_disk(
    owner_url, media_database, quiet_media
):
    # 20 uploads of 1 GiB at once. Each needs 1 GiB plus 3.5 GiB of workspace
    # (shared: one conversion at a time), above a 100 GiB reserve, from
    # 109 GiB free: exactly 5 fit (109 - 4.5 - k >= 100 for k = 0..4).
    policy = AdmissionPolicy(
        mode="enforce",
        warn_pct=99,
        restrict_pct=99,
        critical_pct=99.9,
        max_open_uploads=100,
    )
    set_snapshot(owner_url, free=109 * GIB)
    keys = [fresh_key(owner_url) for _ in range(20)]
    database = Database(url_for("veloraug_media", MEDIA_PASSWORD), max_size=20)
    database.open()
    hooks = Hooks(database, admission=policy)
    answers = []
    start = threading.Barrier(len(keys))

    def upload(text):
        start.wait()
        answers.append(hooks.handle(pre_create(text, size=GIB)))

    try:
        threads = [threading.Thread(target=upload, args=(t,)) for _, t in keys]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
    finally:
        database.close()

    admitted = [a for a in answers if "ChangeFileInfo" in a]
    refused = [a for a in answers if a.get("RejectUpload")]
    assert (len(admitted), len(refused)) == (5, 15)
    assert {a["HTTPResponse"]["StatusCode"] for a in refused} == {507}
    assert sum(key_used(owner_url, k) for k, _ in keys) == 5
    with psycopg.connect(owner_url) as conn:
        (uploading,) = conn.execute(
            "select count(*) from public.media_originals where state = 'uploading'"
        ).fetchone()
    assert uploading == 5


@needs_database
def test_a_stale_snapshot_waits_when_enforced_and_is_only_logged_when_observed(
    owner_url, media_database, quiet_media
):
    set_snapshot(owner_url, free=500 * GIB, age=600)
    _, first = fresh_key(owner_url)
    _, second = fresh_key(owner_url)

    refused = Hooks(media_database, admission=POLICY).handle(pre_create(first))
    observed = Hooks(media_database).handle(pre_create(second))

    assert refused["HTTPResponse"]["StatusCode"] == 503
    assert "ChangeFileInfo" in observed


@needs_database
def test_a_pause_stops_new_uploads_in_every_mode_until_resumed(
    owner_url, media_database, quiet_media
):
    set_snapshot(owner_url, free=500 * GIB)
    with psycopg.connect(owner_url) as conn:
        media_admission.set_paused(conn, True, "Storage maintenance", "owner")
    _, text = fresh_key(owner_url)

    answer = Hooks(media_database).handle(pre_create(text))  # observe mode

    assert answer["HTTPResponse"]["StatusCode"] == 503
    assert answer["HTTPResponse"]["Body"] == PAUSED + "\n"
    with psycopg.connect(owner_url) as conn:
        media_admission.set_paused(conn, False, None, "owner")
        assert media_admission.status(conn)[0:2] == (False, None)
    assert "ChangeFileInfo" in Hooks(media_database).handle(pre_create(text))


@needs_database
def test_admission_off_ignores_storage_entirely(owner_url, media_database, quiet_media):
    with psycopg.connect(owner_url) as conn:
        media_admission.set_paused(conn, True, "x", "owner")
    _, text = fresh_key(owner_url)

    answer = Hooks(media_database, admission=AdmissionPolicy(mode="off")).handle(
        pre_create(text)
    )

    assert "ChangeFileInfo" in answer


# --- The worker's snapshot ----------------------------------------------------


def uploading(owner_url, uploads, size, on_disk, idle_hours):
    original_id = uuid.uuid4()
    with psycopg.connect(owner_url) as conn:
        item = new_item(conn)
        key, _ = grant_upload(conn, item, "Test")
        key_id = key.id
        conn.execute(
            "update public.upload_keys set used_at = now() where id = %s", (key_id,)
        )
        conn.execute(
            """
            insert into public.media_originals
              (id, item_id, upload_key_id, size_bytes, state, created_at)
            values (%s, %s, %s, %s, 'uploading',
                    now() - make_interval(hours => %s))
            """,
            (original_id, item, key_id, size, idle_hours),
        )
    data = uploads / str(original_id)
    data.write_bytes(b"x" * on_disk)
    then = time.time() - idle_hours * 3600
    os.utime(data, (then, then))
    return original_id


@needs_database
def test_the_worker_counts_what_uploads_still_owe_and_drops_stale_ones(
    owner_url, media_database, quiet_media, tmp_path
):
    uploads, output = tmp_path / "uploads", tmp_path / "output"
    uploads.mkdir()
    output.mkdir()
    uploading(owner_url, uploads, 1000, 400, idle_hours=1)
    uploading(owner_url, uploads, 2000, 500, idle_hours=1)
    uploading(owner_url, uploads, 3000, 100, idle_hours=48)
    worker = Worker(media_database, uploads, output, policy=Policy(worker_id="w1"))

    found = worker.write_capacity()

    assert (found["active_uploads"], found["active_owed_bytes"]) == (2, 2100)
    assert (found["stale_uploads"], found["stale_owed_bytes"]) == (1, 2900)
    with psycopg.connect(owner_url) as conn:
        row = conn.execute(
            """
            select active_uploads, active_owed_bytes, worker_id,
                   extract(epoch from now() - sampled_at) between 55 and 120
            from public.media_capacity
            """
        ).fetchone()
    assert row == (2, 2100, "w1", True)


@needs_database
def test_no_snapshot_is_written_while_the_volume_is_missing(
    owner_url, media_database, quiet_media, tmp_path
):
    uploads, output = tmp_path / "uploads", tmp_path / "output"
    uploads.mkdir()
    output.mkdir()
    policy = Policy(root_marker=".veloraug-media-volume")

    Worker(media_database, uploads, output, policy=policy).report_capacity()

    with psycopg.connect(owner_url) as conn:
        assert (
            conn.execute("select count(*) from public.media_capacity").fetchone()[0]
            == 0
        )
