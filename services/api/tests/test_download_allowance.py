"""Downloads on paid passes: one per device, per title, per pass. Migration
0026 and app/downloads.py.

On a real Postgres with Pesapal faked. Skipped without a local test
Postgres: see tests/db_support.py.
"""

# Fixtures imported from other test files are used as arguments.
# ruff: noqa: F811

import json
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from app import playback
from tests.db_support import clear_admins, needs_database
from tests.test_database import as_user
from tests.test_downloads import claims_of, download, items  # noqa: F401
from tests.test_passes import (  # noqa: F401
    api,
    catalogue,
    fake,
    make_api,
    owner,
    pay,
    prices,
)
from tests.test_subscriptions import admin, device_id, new_device  # noqa: F401
from tests.test_viewer import KEY

VECTOR = Path(__file__).parents[2] / "media_gateway" / "test" / "download-vector.json"


def check(claim: str, *, context=playback.DOWNLOAD_CHECK_CONTEXT) -> dict:
    expires = int(time.time()) + 60
    return {
        "X-Velora-Gateway": playback.sign_gateway_check(
            KEY.encode(), uuid.UUID(claim), expires, context=context
        )
    }


def claim_of(response) -> str:
    assert response.status_code == 200, response.text
    return claims_of(response)["d"]


def status_of(api, claim) -> dict:
    response = api.get(f"/api/v1/gateway/downloads/{claim}", headers=check(claim))
    assert response.status_code == 200, response.text
    return response.json()


def finish(api, claim) -> bool:
    """As the gateway, once the file has been sent through."""
    response = api.post(
        f"/api/v1/gateway/downloads/{claim}/complete", headers=check(claim)
    )
    assert response.status_code == 200, response.text
    return response.json()["completed"]


def refused(response, code: str) -> dict:
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == code
    return detail


# --- The grant and the gateway's checks ----------------------------------------


def test_the_claim_and_checks_match_the_gateways_from_the_shared_vector():
    vector = json.loads(VECTOR.read_text())
    key = vector["key"].encode()
    claim = uuid.UUID(vector["claim_id"])
    assert (
        playback.sign_grant(
            key,
            item_id=uuid.UUID(vector["movie_id"]),
            original_id=uuid.UUID(vector["original_id"]),
            expires=vector["expires"],
            purpose="download",
            claim_id=claim,
        )
        == vector["grant"]
    )
    assert (
        playback.sign_gateway_check(
            key,
            claim,
            vector["check_expires"],
            context=playback.DOWNLOAD_CHECK_CONTEXT,
        )
        == vector["check"]
    )
    with pytest.raises(ValueError):
        playback.sign_grant(
            key,
            item_id=claim,
            original_id=claim,
            expires=1,
            purpose="playback",
            claim_id=claim,
        )


@needs_database
def test_only_the_gateway_asks_and_a_session_check_isnt_a_claims(
    api, fake, prices, items
):
    user = uuid.uuid4()
    pay(api, fake, user, "velora_duo")
    phone = new_device(api, user)
    claim = claim_of(download(api, items[0], user, phone))

    for headers in ({}, check(claim, context=playback.GATEWAY_CONTEXT)):
        assert (
            api.get(f"/api/v1/gateway/downloads/{claim}", headers=headers).status_code
            == 401
        )
        assert (
            api.post(
                f"/api/v1/gateway/downloads/{claim}/complete", headers=headers
            ).status_code
            == 401
        )
    assert status_of(api, claim)["open"] is True
    assert status_of(api, str(uuid.uuid4())) == {"open": False, "until": None}


# --- The allowance ---------------------------------------------------------------


@needs_database
def test_each_device_downloads_each_title_once_and_the_grant_closes(
    api, fake, prices, items
):
    movie, episode = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_duo")  # Two devices.
    phone, laptop = new_device(api, user), new_device(api, user, "Laptop")

    first = download(api, movie, user, phone)
    claim = claim_of(first)
    assert first.json()["allowance"] == {"used": 1, "limit": 2}
    # Asked again before it's done: the same claim, to restart.
    assert claim_of(download(api, movie, user, phone)) == claim

    assert finish(api, claim) is True
    assert finish(api, claim) is True, "a repeat changes nothing"
    assert status_of(api, claim) == {"open": False, "until": None}

    again = refused(download(api, movie, user, phone), "download_used_on_device")
    assert (again["used"], again["limit"]) == (1, 2)
    assert "Renew" in again["message"]
    # Another title, and another device, are their own.
    assert download(api, episode, user, phone).status_code == 200
    other = download(api, movie, user, laptop)
    assert other.json()["allowance"] == {"used": 2, "limit": 2}


@needs_database
def test_a_title_downloads_on_as_many_devices_as_the_plan_allows(
    api, fake, prices, items
):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_duo")
    phone, laptop = new_device(api, user), new_device(api, user, "Laptop")
    for device in (phone, laptop):
        finish(api, claim_of(download(api, movie, user, device)))

    # A new device, after one is removed, finds both places used.
    api.delete(f"/api/v1/me/devices/{device_id(phone)}", headers=as_user(user))
    tablet = new_device(api, user, "Tablet")
    full = refused(download(api, movie, user, tablet), "download_slots_full")
    assert (full["used"], full["limit"]) == (2, 2)
    assert "all 2 devices" in full["message"]


@needs_database
def test_three_devices_on_a_three_device_plan(api, fake, prices, items):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_max")
    devices = [new_device(api, user, f"Device {n}") for n in range(3)]
    for n, device in enumerate(devices, start=1):
        response = download(api, movie, user, device)
        assert response.json()["allowance"] == {"used": n, "limit": 3}
        finish(api, claim_of(response))


@needs_database
def test_a_failed_download_can_be_tried_again(api, fake, prices, items):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    phone = new_device(api, user)
    claim = claim_of(download(api, movie, user, phone))

    # Its grant ran out before the file was sent through.
    prices.execute(
        "update public.download_claims set created_at = now() - interval '2 days', "
        "expires_at = now() - interval '1 minute' where id = %s",
        (claim,),
    )
    assert status_of(api, claim)["open"] is False

    retry = download(api, movie, user, phone)
    assert claim_of(retry) != claim
    assert retry.json()["allowance"] == {"used": 1, "limit": 1}
    (state,) = prices.execute(
        "select state from public.download_claims where id = %s", (claim,)
    ).fetchone()
    assert state == "expired"
    # A late report for the lapsed one doesn't take a second place.
    assert finish(api, claim) is False


@needs_database
def test_a_renewal_downloads_again(api, fake, prices, items):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    phone = new_device(api, user)
    finish(api, claim_of(download(api, movie, user, phone)))
    refused(download(api, movie, user, phone), "download_used_on_device")

    pay(api, fake, user, "velora_flex")  # Queued after the first.
    prices.execute(
        "update public.passes set starts_at = starts_at - interval '14 days 1 minute', "
        "ends_at = ends_at - interval '14 days 1 minute' where user_id = %s",
        (user,),
    )

    renewed = download(api, movie, user, phone)
    assert renewed.json()["allowance"] == {"used": 1, "limit": 1}


@needs_database
def test_devices_at_once_never_take_more_places_than_there_are(
    api, fake, prices, items
):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_max")
    first = new_device(api, user, "First")
    finish(api, claim_of(download(api, movie, user, first)))
    api.delete(f"/api/v1/me/devices/{device_id(first)}", headers=as_user(user))
    racers = [new_device(api, user, f"Racer {n}") for n in range(3)]

    with ThreadPoolExecutor(3) as pool:
        answers = list(pool.map(lambda d: download(api, movie, user, d), racers))

    assert sorted(a.status_code for a in answers) == [200, 200, 409]
    (held,) = prices.execute(
        "select count(*) from public.download_claims where user_id = %s "
        "and state in ('pending', 'completed')",
        (user,),
    ).fetchone()
    assert held == 3


# --- Who isn't counted ---------------------------------------------------------


@needs_database
def test_admins_and_free_service_downloads_arent_counted(
    app_url, fake, prices, items, admin
):
    response = download_as(app_url, fake, admin, items[0], passes_required=True)
    assert response.json()["allowance"] is None
    assert "d" not in claims_of(response)
    free = download_as(app_url, fake, uuid.uuid4(), items[0], passes_required=False)
    assert free.json()["allowance"] is None
    (count,) = prices.execute("select count(*) from public.download_claims").fetchone()
    assert count == 0


def download_as(app_url, fake, user, item_id, **changes):
    with TestClient(make_api(app_url, fake, **changes)) as client:
        return download(client, item_id, user)


# --- The database's own checks ---------------------------------------------------


@needs_database
def test_the_database_refuses_claims_the_rules_dont_allow(
    api, fake, prices, items, app_url
):
    movie, _ = items
    user, stranger = uuid.uuid4(), uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    phone = new_device(api, user)
    claim = claim_of(download(api, movie, user, phone))
    (pass_id,) = prices.execute(
        "select pass_id from public.download_claims where id = %s", (claim,)
    ).fetchone()

    with psycopg.connect(app_url, autocommit=True) as conn:
        conn.execute("select set_config('app.user_id', %s, false)", (str(user),))
        # Not completed, or freed, by the API's role.
        for state in ("completed", "reset"):
            assert (
                conn.execute(
                    "update public.download_claims set state = %s where id = %s",
                    (state, claim),
                ).rowcount
                == 0
            )
        # Not a second place on the same device.
        with pytest.raises(psycopg.errors.UniqueViolation):
            conn.execute(
                "insert into public.download_claims (user_id, pass_id, device_id, "
                "item_id, title, expires_at) values (%s, %s, %s, %s, 'x', "
                "now() + interval '1 hour')",
                (user, pass_id, device_id(phone), movie),
            )
        # Not on someone else's pass.
        conn.execute("select set_config('app.user_id', %s, false)", (str(stranger),))
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute(
                "insert into public.download_claims (user_id, pass_id, device_id, "
                "item_id, title, expires_at) values (%s, %s, %s, %s, 'x', "
                "now() + interval '1 hour')",
                (stranger, pass_id, device_id(phone), movie),
            )


# --- Admins ------------------------------------------------------------------------


@needs_database
def test_admins_see_downloads_and_reset_one(app_url, editor_url, fake, prices, items):
    movie, _ = items
    admin_id, user = uuid.uuid4(), uuid.uuid4()
    clear_admins(prices)
    prices.execute("insert into public.admins (user_id) values (%s)", (admin_id,))
    try:
        with TestClient(make_api(app_url, fake, editor_url)) as client:
            pay(client, fake, user, "velora_flex")
            phone = new_device(client, user)
            claim = claim_of(download(client, movie, user, phone))
            finish(client, claim)

            detail = client.get(
                f"/api/v1/admin/billing/users/{user}", headers=as_user(admin_id)
            ).json()
            (shown,) = detail["downloads"]
            assert shown["id"] == claim and shown["state"] == "completed"
            assert shown["title"] == "Fast X - VJ Junior"
            assert shown["device_label"] == "Phone"

            reset = client.post(
                f"/api/v1/admin/billing/users/{user}/downloads/{claim}/reset",
                headers=as_user(admin_id),
            )
            assert reset.status_code == 200, reset.text
            assert download(client, movie, user, phone).status_code == 200
            again = client.post(
                f"/api/v1/admin/billing/users/{user}/downloads/{claim}/reset",
                headers=as_user(admin_id),
            )
            assert again.status_code == 404
            assert (
                client.post(
                    f"/api/v1/admin/billing/users/{user}/downloads/{claim}/reset",
                    headers=as_user(user),
                ).status_code
                == 403
            )
    finally:
        clear_admins(prices)
