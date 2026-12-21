# ruff: noqa: F811 (the fixtures imported from test_media_worker)
"""Milestone 4: cleanup of local media, with a dry run, only of categories
asked for, only when enabled, re-checked under a row lock, and recorded.
On a real local Postgres, as veloraug_media; files in temporary folders.
See app/media_cleanup.py.
"""

import os
import time
import uuid
from pathlib import Path

import psycopg
import pytest

from app import media_cleanup
from app.media_cleanup import (
    QUARANTINE,
    Cleaner,
    CleanupBusy,
    CleanupDisabled,
    CleanupPolicy,
    CleanupSettings,
    discard_failed,
    unsafe,
)
from app.media_worker import Policy, Worker
from tests.db_support import needs_database
from tests.test_media_worker import (  # noqa: F401 (fixtures)
    FakeTools,
    folders,
    media_database,
    new_original,
    quiet_queue,
    row,
)

ON = CleanupPolicy(enabled=True)
HOUR = 3600


def make_old(owner_url, original_id, hours, path: Path | None = None):
    """The original, and its file, as if made `hours` ago."""
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set created_at = now() - "
            "make_interval(hours => %s), updated_at = now() - "
            "make_interval(hours => %s) where id = %s",
            (hours, hours, original_id),
        )
    if path is not None:
        then = time.time() - hours * HOUR
        os.utime(path, (then, then))


def set_state(owner_url, original_id, state, **extra):
    sets = "".join(f", {k} = %({k})s" for k in extra)
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            f"update public.media_originals set state = %(state)s{sets} "
            "where id = %(id)s",
            {"id": original_id, "state": state, **extra},
        )


def actions(owner_url, run_id=None):
    with psycopg.connect(owner_url) as conn:
        return conn.execute(
            """
            select category, action, status, name, operator
            from public.media_cleanup_actions
            where %s::uuid is null or run_id = %s order by id
            """,
            (run_id, run_id),
        ).fetchall()


@pytest.fixture
def quiet_cleanup(owner_url, app_url):
    with psycopg.connect(owner_url) as conn:
        conn.execute("delete from public.media_cleanup_actions")


# --- No database ---------------------------------------------------------------


def test_cleanup_is_off_and_does_nothing_by_itself_by_default(monkeypatch):
    policy = CleanupSettings().policy()
    assert (policy.enabled, policy.auto_categories) == (False, ())
    assert policy.upload_expiry_hours == 360  # past the 14-day resume window
    monkeypatch.setenv("VELORAUG_MEDIA_CLEANUP_AUTO_CATEGORIES", "published_leftover")
    assert CleanupSettings().policy().auto_categories == ("published_leftover",)
    monkeypatch.setenv("VELORAUG_MEDIA_CLEANUP_AUTO_CATEGORIES", "everything")
    with pytest.raises(ValueError):
        CleanupSettings()


def test_unsafe_paths_are_never_touched(tmp_path, monkeypatch):
    root = tmp_path / "uploads"
    root.mkdir()
    (root / "file").write_bytes(b"x")
    outside = tmp_path / "secret"
    outside.write_bytes(b"x")
    assert unsafe(root, root / "file") is None
    assert unsafe(root, root) == "the media folder itself"
    assert unsafe(root, root / ".." / "secret") == "outside its folder"
    assert unsafe(root, root / "gone") == "gone"
    assert unsafe(tmp_path / "missing", root / "file") == "media folder missing"
    # Something mounted inside the folder is another filesystem.
    real = Path.lstat

    def other_device(self, *args, **kwargs):
        found = real(self, *args, **kwargs)
        if self.name == "file":
            fields = list(found)
            fields[2] = found.st_dev + 1  # st_dev
            return os.stat_result(fields)
        return found

    monkeypatch.setattr(Path, "lstat", other_device)
    assert unsafe(root, root / "file") == "on another filesystem"


def test_a_symbolic_link_is_unsafe(tmp_path):
    root = tmp_path / "uploads"
    root.mkdir()
    target = tmp_path / "precious"
    target.write_bytes(b"x")
    try:
        (root / "link").symlink_to(target)
    except OSError:
        pytest.skip("this system can't make symbolic links")
    assert unsafe(root, root / "link") == "symbolic link"


# --- On a real Postgres ----------------------------------------------------------


@needs_database
def test_the_dry_run_lists_exactly_what_apply_then_does(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    published = new_original(owner_url, uploads)
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set state = 'ready', ready_at = now() "
            "where id = %s",
            (published,),
        )
    (uploads / f"{published}.info").write_text("{}")
    queued = new_original(owner_url, uploads)
    (output / str(queued)).mkdir()
    (output / str(queued) / "seg_00001.m4s").write_bytes(b"x" * 300)
    cleaner = Cleaner(media_database, uploads, output, ON, operator="test")
    wanted = ["published_leftover", "stale_workspace"]

    dry = cleaner.run(wanted, apply=False)
    planned = {(e.folder, e.name, e.category, e.bytes) for e in dry.planned}
    assert planned == {
        ("uploads", str(published), "published_leftover", 1002),
        ("output", str(queued), "stale_workspace", 300),
    }
    assert (uploads / str(published)).exists()  # the dry run changed nothing
    assert actions(owner_url) == []

    done = cleaner.run(wanted, apply=True)

    assert {(e.folder, e.name) for e in done.planned} == {p[:2] for p in planned}
    assert done.outcomes == {"done": 2}
    assert done.bytes_freed == 1302
    assert not (uploads / str(published)).exists()
    assert not (uploads / f"{published}.info").exists()
    assert not (output / str(queued)).exists()
    assert (uploads / str(queued)).exists()  # its source is still queued
    assert sorted(actions(owner_url, done.run_id)) == [
        ("published_leftover", "delete", "done", str(published), "test"),
        ("stale_workspace", "delete", "done", str(queued), "test"),
    ]
    # Running again finds nothing more to do.
    assert cleaner.run(wanted, apply=True).planned == []


@needs_database
def test_apply_refuses_while_cleanup_is_disabled(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads, state="refused")
    cleaner = Cleaner(media_database, uploads, output)  # the default: off

    with pytest.raises(CleanupDisabled):
        cleaner.run(["refused_leftover"], apply=True)

    assert (uploads / str(original_id)).exists()
    assert actions(owner_url) == []


@needs_database
def test_only_the_categories_asked_for_are_touched(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    refused = new_original(owner_url, uploads, state="refused")
    removed = new_original(owner_url, uploads, state="removed")

    Cleaner(media_database, uploads, output, ON).run(["refused_leftover"], apply=True)

    assert not (uploads / str(refused)).exists()
    assert (uploads / str(removed)).exists()
    with pytest.raises(ValueError):
        Cleaner(media_database, uploads, output, ON).plan(["everything"])


@needs_database
def test_uploads_that_may_still_resume_are_never_ended(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    recent = new_original(owner_url, uploads, state="uploading")
    make_old(owner_url, recent, 2, uploads / str(recent))
    writing = new_original(owner_url, uploads, state="uploading")
    make_old(owner_url, writing, 400, uploads / str(writing))
    (uploads / f"{writing}.lock").write_text("")  # tusd is writing it now
    abandoned = new_original(owner_url, uploads, state="uploading")
    make_old(owner_url, abandoned, 48, uploads / str(abandoned))
    cleaner = Cleaner(media_database, uploads, output, ON)

    found = {e.name: e.category for e in cleaner.inventory()}
    assert found[str(recent)] == "active_upload"
    assert found[str(writing)] == "active_upload"
    assert found[str(abandoned)] == "abandoned_upload"  # for review, not expiry

    assert cleaner.run(["expired_upload"], apply=True).planned == []
    assert [row(owner_url, i)[0] for i in (recent, writing, abandoned)] == [
        "uploading"
    ] * 3


@needs_database
def test_an_expired_upload_is_marked_removed_before_its_files_go(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads, state="uploading")
    (uploads / f"{original_id}.info").write_text("{}")
    make_old(owner_url, original_id, 400, uploads / str(original_id))

    result = Cleaner(media_database, uploads, output, ON).run(
        ["expired_upload"], apply=True
    )

    assert result.outcomes == {"done": 1}
    state, *_, reason = row(owner_url, original_id)
    assert state == "removed"
    assert reason == "Removed after 400 hours without progress."
    assert not (uploads / str(original_id)).exists()
    assert not (uploads / f"{original_id}.info").exists()


@needs_database
def test_a_cleanup_that_crashes_midway_is_finished_by_the_next_run(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup, monkeypatch
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads, state="uploading")
    make_old(owner_url, original_id, 400, uploads / str(original_id))
    cleaner = Cleaner(media_database, uploads, output, ON)

    def crash(*args):
        raise OSError("worker stopped")

    # Dies after the state change is committed, before the files go.
    monkeypatch.setattr(cleaner, "_delete", crash)
    first = cleaner.run(["expired_upload"], apply=True)
    assert first.outcomes == {"failed": 1}
    assert row(owner_url, original_id)[0] == "removed"
    assert (uploads / str(original_id)).exists()
    monkeypatch.undo()

    found = {e.name: e.category for e in cleaner.inventory()}
    assert found[str(original_id)] == "removed_leftover"
    second = cleaner.run(["removed_leftover"], apply=True)
    assert second.outcomes == {"done": 1}
    assert not (uploads / str(original_id)).exists()


@needs_database
def test_a_run_that_died_leaves_its_pending_actions_marked_interrupted(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            """
            insert into public.media_cleanup_actions
              (run_id, folder, name, category, action, operator)
            values (%s, 'output', 'x', 'stale_workspace', 'delete', 'worker')
            """,
            (uuid.uuid4(),),
        )

    Cleaner(media_database, uploads, output, ON).run(["stale_workspace"], apply=True)

    assert actions(owner_url) == [
        ("stale_workspace", "delete", "interrupted", "x", "worker")
    ]


@needs_database
def test_two_cleanups_never_run_at_once(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    new_original(owner_url, uploads, state="refused")
    with psycopg.connect(owner_url) as holder:
        holder.execute(
            "select pg_advisory_xact_lock(%s)", (media_cleanup.CLEANUP_LOCK,)
        )
        with pytest.raises(CleanupBusy):
            Cleaner(media_database, uploads, output, ON).run(
                ["refused_leftover"], apply=True
            )


@needs_database
def test_an_original_claimed_after_planning_is_left_alone(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup, monkeypatch
):
    uploads, output = folders
    original_id = new_original(owner_url, uploads)
    (output / str(original_id)).mkdir()
    (output / str(original_id) / "seg_00001.m4s").write_bytes(b"x")
    cleaner = Cleaner(media_database, uploads, output, ON)
    planned = cleaner.plan(["stale_workspace"])
    # The worker claims it between the plan and the action.
    worker = Worker(media_database, uploads, output, policy=Policy(worker_id="w"))
    assert worker.claim() == original_id
    monkeypatch.setattr(cleaner, "plan", lambda categories: planned)

    result = cleaner.run(["stale_workspace"], apply=True)

    assert result.outcomes == {"skipped": 1}
    assert (output / str(original_id) / "seg_00001.m4s").exists()
    with psycopg.connect(owner_url) as conn:
        (detail,) = conn.execute(
            "select detail from public.media_cleanup_actions"
        ).fetchone()
    assert detail == "changed: now leased"


@needs_database
def test_orphans_are_quarantined_then_deleted_only_once_expired(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    orphan = str(uuid.uuid4())
    (uploads / orphan).write_bytes(b"y" * 50)
    (uploads / "notes.txt").write_text("not ours")
    now = [time.time()]
    cleaner = Cleaner(media_database, uploads, output, ON, clock=lambda: now[0])

    moved = cleaner.run(["orphan"], apply=True)

    assert moved.outcomes == {"done": 1}
    assert moved.bytes_freed == 0  # moved, not deleted
    assert not (uploads / orphan).exists()
    [stamp] = list((uploads / QUARANTINE).iterdir())
    assert (stamp / orphan).read_bytes() == b"y" * 50
    assert (uploads / "notes.txt").exists()  # unknown_name wasn't asked for
    assert cleaner.run(["quarantine_expired"], apply=True).planned == []

    now[0] += 73 * HOUR
    gone = cleaner.run(["quarantine_expired"], apply=True)

    assert gone.outcomes == {"done": 1}
    assert not (stamp / orphan).exists()


@needs_database
def test_the_worker_cleans_by_itself_only_when_enabled_with_categories(
    owner_url, media_database, folders, quiet_queue, quiet_cleanup
):
    uploads, output = folders
    refused = new_original(owner_url, uploads, state="refused")
    off = Cleaner(
        media_database, uploads, output, CleanupPolicy(enabled=True)
    )  # no categories
    assert off.maybe_run_auto() is None
    auto = CleanupPolicy(enabled=True, auto_categories=("refused_leftover",))
    worker = Worker(
        media_database,
        uploads,
        output,
        run=FakeTools(),
        cleaner=Cleaner(media_database, uploads, output, auto),
    )

    worker.run_once()

    assert not (uploads / str(refused)).exists()
    assert worker.cleaner.maybe_run_auto() is None  # not again so soon


@needs_database
def test_a_failed_original_can_be_discarded_for_the_worker_to_remove(
    owner_url, media_database, folders, quiet_queue
):
    uploads, _ = folders
    failed = new_original(owner_url, uploads, state="failed")
    ready = new_original(owner_url, uploads, state="received")

    assert discard_failed(media_database, failed) is True
    assert discard_failed(media_database, ready) is False
    assert row(owner_url, failed)[0] == "removing"
    assert row(owner_url, ready)[0] == "received"
