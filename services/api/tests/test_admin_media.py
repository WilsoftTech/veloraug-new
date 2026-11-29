# ruff: noqa: F811 (fixtures imported from other test files)
"""Milestone 6: Admin → Storage & media. What admins see, the four actions
they may take, that only admins may, and that nothing private is returned.
On a real local Postgres; the worker's side with temporary folders.
"""

import json
import os
import uuid

import psycopg
import pytest

from app.media_cleanup import Cleaner, CleanupPolicy
from app.media_worker import Policy, Worker
from tests.db_support import needs_database, new_item
from tests.test_database import as_user
from tests.test_media_worker import media_database  # noqa: F401
from tests.test_passes import fake, prices  # noqa: F401
from tests.test_settings import admin_api  # noqa: F401
from tests.test_viewer import owner  # noqa: F401

BASE = "/api/v1/admin/media"
pytestmark = needs_database


@pytest.fixture
def clean_media(owner_url, app_url):
    def reset():
        with psycopg.connect(owner_url) as conn:
            conn.execute(
                "update public.media_originals set state = 'failed' where state in "
                "('uploading', 'received', 'checking', 'converting', 'publishing', "
                "'removing')"
            )
            for table in (
                "media_capacity",
                "media_capacity_history",
                "media_alerts",
                "media_cleanup_preview",
                "media_cleanup_requests",
                "media_cleanup_actions",
            ):
                conn.execute(f"delete from public.{table}")
            conn.execute(
                "update public.media_admission set paused = false, reason = null"
            )
            # Older originals from other tests aren't this test's.
            conn.execute(
                "update public.media_originals set updated_at = now() - "
                "interval '30 days' where state = 'failed'"
            )

    reset()
    yield
    reset()


def original(owner_url, state="received", size=2_000_000, **columns):
    with psycopg.connect(owner_url) as conn:
        item = new_item(conn)
        (key,) = conn.execute(
            """
            insert into public.upload_keys
              (item_id, key_hash, label, expires_at, used_at)
            values (%s, %s, 'Test', now() + interval '1 day', now()) returning id
            """,
            (item, os.urandom(32)),
        ).fetchone()
        original_id = uuid.uuid4()
        conn.execute(
            """
            insert into public.media_originals
              (id, item_id, upload_key_id, size_bytes, state)
            values (%s, %s, %s, %s, %s)
            """,
            (original_id, item, key, size, state),
        )
        if columns:
            sets = ", ".join(f"{k} = %({k})s" for k in columns)
            conn.execute(
                f"update public.media_originals set {sets} where id = %(id)s",
                {"id": original_id, **columns},
            )
    return original_id


def state_of(owner_url, original_id):
    with psycopg.connect(owner_url) as conn:
        return conn.execute(
            "select state, attempts, failure_code from public.media_originals "
            "where id = %s",
            (original_id,),
        ).fetchone()


# --- Only admins ---------------------------------------------------------------


def test_nobody_but_an_admin_sees_or_does_anything(admin_api, clean_media):
    api, _ = admin_api
    stranger = as_user(uuid.uuid4())
    target = uuid.uuid4()
    for method, path, body in [
        ("GET", "/storage", None),
        ("GET", "/jobs", None),
        ("POST", "/admission", {"paused": True, "reason": "x"}),
        ("POST", f"/originals/{target}/retry", None),
        ("POST", f"/originals/{target}/discard", None),
        ("POST", "/cleanup", {"categories": ["published_leftover"]}),
    ]:
        response = api.request(method, BASE + path, json=body, headers=stranger)
        assert response.status_code == 403, (path, response.text)


def test_the_database_functions_refuse_a_non_admin_too(owner_url, editor_url):
    target = original(owner_url, state="failed")
    with psycopg.connect(editor_url) as conn:
        conn.execute(
            "select set_config('app.user_id', %s, false)", (str(uuid.uuid4()),)
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select public.media_retry_original(%s)", (target,))
    assert state_of(owner_url, target)[0] == "failed"


# --- What admins see --------------------------------------------------------------


def test_storage_shows_the_disk_queue_alerts_and_cleanup(
    admin_api, clean_media, owner_url
):
    api, admin = admin_api
    original(owner_url, size=3_000_000_000)
    original(owner_url, state="failed", failure_code="output_limit")
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            """
            insert into public.media_capacity
              (id, sampled_at, free_bytes, total_bytes, active_uploads,
               active_owed_bytes, stale_uploads, stale_owed_bytes, worker_id)
            values (1, now() - interval '70 seconds', 300, 1000, 2, 50, 1, 20, 'w')
            """
        )
        conn.execute(
            "insert into public.media_capacity_history values "
            "(now() - interval '2 hours', 400, 1000), "
            "(now() - interval '1 hour', 300, 1000)"
        )
        conn.execute(
            """
            insert into public.media_alerts (key, source, severity, firing, summary,
              first_seen_at, last_change_at)
            values ('media_disk', 'worker', 'warning', true, 'Media disk 70% used',
                    now(), now()),
                   ('queue_age', 'worker', 'warning', false, 'old', now(), now())
            """
        )
        conn.execute(
            """
            insert into public.media_cleanup_preview values
              ('published_leftover', 'eligible', 3, 9000, now()),
              ('orphan', 'review', 1, 50, now())
            """
        )

    response = api.get(BASE + "/storage", headers=as_user(admin))

    assert response.status_code == 200, response.text
    body = response.json()
    capacity = body["capacity"]
    assert (capacity["used_pct"], capacity["active_uploads"]) == (70.0, 2)
    assert capacity["age_seconds"] < 30 and body["worker_ok"] is True
    assert [p["used_pct"] for p in body["trend"]] == [60.0, 70.0]
    queue = {q["state"]: q["count"] for q in body["queue"]}
    assert queue["received"] == 1 and queue["failed"] >= 1
    assert {"state": "failed", "code": "output_limit", "count": 1} in body["failures"]
    assert [a["key"] for a in body["alerts"]] == ["media_disk"]
    preview = {p["category"]: p for p in body["preview"]}
    assert preview["published_leftover"]["requestable"] is True
    assert preview["orphan"]["requestable"] is False  # review: CLI only
    assert body["admission"]["paused"] is False
    text = json.dumps(body)
    for private in ("/srv", "/mnt", "r2.cloudflarestorage", "postgresql://", "@"):
        assert private not in text


def test_jobs_show_titles_progress_and_queue_places(admin_api, clean_media, owner_url):
    api, admin = admin_api
    first = original(owner_url)
    second = original(owner_url)
    converting = original(
        owner_url, state="converting", progress=40, width=1920, height=1080
    )
    failed = original(owner_url, state="failed", failure_code="converter_unavailable")

    response = api.get(BASE + "/jobs", headers=as_user(admin))

    assert response.status_code == 200, response.text
    jobs = {j["id"]: j for j in response.json()["jobs"]}
    assert jobs[str(first)]["queue_position"] < jobs[str(second)]["queue_position"]
    assert jobs[str(converting)]["progress"] == 40
    assert jobs[str(converting)]["queue_position"] is None
    assert jobs[str(failed)]["can_retry"] is True
    assert jobs[str(first)]["can_discard"] is True
    assert jobs[str(converting)]["can_discard"] is False
    assert jobs[str(first)]["title"]
    only = api.get(
        BASE + "/jobs", params={"state": ["converting"]}, headers=as_user(admin)
    ).json()
    assert [j["id"] for j in only["jobs"]] == [str(converting)]
    bad = api.get(BASE + "/jobs", params={"state": ["nope"]}, headers=as_user(admin))
    assert bad.status_code == 422


# --- What admins do ----------------------------------------------------------------


def test_a_failed_original_can_be_retried_and_nothing_else(
    admin_api, clean_media, owner_url
):
    api, admin = admin_api
    failed = original(owner_url, state="failed", attempts=4, failure_code="timeout")
    queued = original(owner_url)

    assert (
        api.post(f"{BASE}/originals/{failed}/retry", headers=as_user(admin)).status_code
        == 204
    )
    assert state_of(owner_url, failed) == ("received", 0, None)
    again = api.post(f"{BASE}/originals/{queued}/retry", headers=as_user(admin))
    assert again.status_code == 409


def test_discard_takes_failed_or_unstarted_originals_only(
    admin_api, clean_media, owner_url
):
    api, admin = admin_api
    queued = original(owner_url)
    held = original(owner_url)
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set lease_owner = 'w', "
            "lease_expires_at = now() + interval '5 minutes' where id = %s",
            (held,),
        )

    ok = api.post(f"{BASE}/originals/{queued}/discard", headers=as_user(admin))
    refused = api.post(f"{BASE}/originals/{held}/discard", headers=as_user(admin))

    assert ok.status_code == 204
    assert state_of(owner_url, queued)[0] == "removing"
    assert refused.status_code == 409
    assert state_of(owner_url, held)[0] == "received"


def test_uploads_can_be_paused_with_a_reason_and_resumed(admin_api, clean_media):
    api, admin = admin_api

    no_reason = api.post(
        BASE + "/admission", json={"paused": True}, headers=as_user(admin)
    )
    paused = api.post(
        BASE + "/admission",
        json={"paused": True, "reason": "Storage maintenance"},
        headers=as_user(admin),
    )
    resumed = api.post(
        BASE + "/admission", json={"paused": False}, headers=as_user(admin)
    )

    assert no_reason.status_code == 400
    assert paused.json()["paused"] is True
    assert paused.json()["reason"] == "Storage maintenance"
    assert paused.json()["changed_by"] == f"admin:{admin}"
    assert resumed.json() == {**resumed.json(), "paused": False, "reason": None}


def test_cleanup_requests_take_only_eligible_categories_one_at_a_time(
    admin_api, clean_media
):
    api, admin = admin_api

    review = api.post(
        BASE + "/cleanup", json={"categories": ["orphan"]}, headers=as_user(admin)
    )
    first = api.post(
        BASE + "/cleanup",
        json={"categories": ["published_leftover", "stale_workspace"]},
        headers=as_user(admin),
    )
    second = api.post(
        BASE + "/cleanup",
        json={"categories": ["refused_leftover"]},
        headers=as_user(admin),
    )

    assert review.status_code == 422
    assert first.status_code == 202, first.text
    assert first.json()["status"] == "pending"
    assert second.status_code == 409


# --- The worker's side ---------------------------------------------------------------


def test_the_worker_refuses_a_request_while_cleanup_is_disabled_then_does_it(
    admin_api, clean_media, owner_url, media_database, tmp_path
):
    api, admin = admin_api
    uploads, output = tmp_path / "uploads", tmp_path / "output"
    uploads.mkdir()
    output.mkdir()
    refused_id = original(owner_url, state="refused")
    (uploads / str(refused_id)).write_bytes(b"x" * 100)
    ask = {"categories": ["refused_leftover"]}

    api.post(BASE + "/cleanup", json=ask, headers=as_user(admin))
    off = Cleaner(media_database, uploads, output)
    assert off.run_requests() == "refused"
    assert (uploads / str(refused_id)).exists()

    api.post(BASE + "/cleanup", json=ask, headers=as_user(admin))
    on = Cleaner(media_database, uploads, output, CleanupPolicy(enabled=True))
    assert on.run_requests() == "done"
    assert on.run_requests() is None
    assert not (uploads / str(refused_id)).exists()

    body = api.get(BASE + "/storage", headers=as_user(admin)).json()
    assert [r["status"] for r in body["requests"]] == ["done", "refused"]
    assert body["requests"][0]["bytes_freed"] == 100
    assert body["actions"][0]["status"] == "done"
    with psycopg.connect(owner_url) as conn:
        (operator,) = conn.execute(
            "select operator from public.media_cleanup_actions"
        ).fetchone()
    assert operator == f"admin:{admin}"


def test_the_worker_writes_the_preview_and_an_hourly_sample(
    clean_media, owner_url, media_database, tmp_path
):
    uploads, output = tmp_path / "uploads", tmp_path / "output"
    uploads.mkdir()
    output.mkdir()
    refused_id = original(owner_url, state="refused")
    (uploads / str(refused_id)).write_bytes(b"x" * 100)
    worker = Worker(media_database, uploads, output, policy=Policy())

    Cleaner(media_database, uploads, output).write_preview()
    worker.write_capacity()
    worker.write_capacity()  # within the hour: one sample only

    with psycopg.connect(owner_url) as conn:
        assert conn.execute(
            "select category, verdict, entries, bytes from public.media_cleanup_preview"
        ).fetchall() == [("refused_leftover", "eligible", 1, 100)]
        (samples,) = conn.execute(
            "select count(*) from public.media_capacity_history"
        ).fetchone()
    assert samples == 1
