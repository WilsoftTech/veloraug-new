"""Admins revoke what an account was given, and it is reset with it.

A pass of any kind (bought, free days or a redeemed gift) ends at once: what
it plays stops, its download places are freed, and the passes queued behind
it move up. A device an admin removes frees the download places it held.
app/passes.py's revoke, app/downloads.py's reset_device.

On a real Postgres with Pesapal faked. Skipped without a local test
Postgres: see tests/db_support.py.
"""

# Fixtures imported from other test files are used as arguments.
# ruff: noqa: F811

import uuid

import pytest
from fastapi.testclient import TestClient

from tests.db_support import clear_admins, needs_database
from tests.test_database import as_user
from tests.test_download_allowance import claim_of, finish, refused
from tests.test_downloads import download, items  # noqa: F401
from tests.test_passes import (  # noqa: F401
    catalogue,
    fake,
    make_api,
    owner,
    pay,
    prices,
)
from tests.test_subscriptions import device_id, new_device, watch

BILLING = "/api/v1/admin/billing/users"


@pytest.fixture
def staff(app_url, editor_url, fake, prices):
    """The API with an admin and the editor's database. Answers (client,
    admin)."""
    admin = uuid.uuid4()
    clear_admins(prices)
    prices.execute("insert into public.admins (user_id) values (%s)", (admin,))
    try:
        with TestClient(make_api(app_url, fake, editor_url)) as client:
            yield client, admin
    finally:
        clear_admins(prices)


def passes_of(conn, user) -> list[tuple]:
    """(id, payment_id, grant_id, starts_at, ends_at, revoked_at), oldest
    first."""
    return conn.execute(
        "select id, payment_id, grant_id, starts_at, ends_at, revoked_at "
        "from public.passes where user_id = %s order by created_at",
        (user,),
    ).fetchall()


def revoke(api, admin, user, pass_id):
    return api.post(f"{BILLING}/{user}/passes/{pass_id}/revoke", headers=as_user(admin))


@needs_database
def test_revoking_a_paid_pass_resets_it_and_moves_the_next_one_up(
    staff, fake, prices, items
):
    api, admin = staff
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    pay(api, fake, user, "velora_flex")  # Queued after the first.
    phone = new_device(api, user)
    claim = claim_of(download(api, movie, user, phone))
    finish(api, claim)
    first, second = passes_of(prices, user)
    assert second[3] == first[4]

    response = revoke(api, admin, user, first[0])

    assert response.status_code == 200, response.text
    assert response.json() == {"pass_id": str(first[0]), "source": "paid"}
    first_now, second_now = passes_of(prices, user)
    assert first_now[5] is not None
    # The next pass runs now, whole.
    assert second_now[5] is None
    assert second_now[3] <= first_now[5]
    assert second_now[4] - second_now[3] == second[4] - second[3]
    # Its download was freed: the device downloads again on the next pass.
    (state,) = prices.execute(
        "select state from public.download_claims where id = %s", (claim,)
    ).fetchone()
    assert state == "reset"
    assert download(api, movie, user, phone).status_code == 200
    # The payment is still a payment: refunding is its own step.
    (payment_state,) = prices.execute(
        "select state from public.payments where id = %s", (first[1],)
    ).fetchone()
    assert payment_state == "completed"
    # Once only.
    again = revoke(api, admin, user, first[0])
    assert again.status_code == 409
    assert "revoked already" in again.json()["detail"]


@needs_database
def test_revoking_free_days_stops_watching(staff, prices, items):
    api, admin = staff
    movie, _ = items
    user = uuid.uuid4()
    given = api.post(
        f"{BILLING}/{user}/grants",
        json={"plan_id": "velora_duo", "days": 3, "reason": "Sorry for the outage"},
        headers=as_user(admin),
    )
    assert given.status_code == 201, given.text
    phone = new_device(api, user)
    assert watch(api, movie, user, phone).status_code == 200

    response = revoke(api, admin, user, given.json()["id"])

    assert response.status_code == 200, response.text
    assert response.json()["source"] == "free_days"
    (ended,) = prices.execute(
        "select count(*) from public.playback_sessions where user_id = %s "
        "and ended_at is null",
        (user,),
    ).fetchone()
    assert ended == 0
    assert watch(api, movie, user, phone).status_code != 200
    shown = api.get(f"{BILLING}/{user}", headers=as_user(admin)).json()
    assert shown["passes"][0]["revoked_at"] is not None


@needs_database
def test_only_admins_revoke_and_only_the_accounts_own_passes(staff, fake, prices):
    api, admin = staff
    user, other = uuid.uuid4(), uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    ((pass_id, *_),) = passes_of(prices, user)

    assert revoke(api, user, user, pass_id).status_code == 403
    assert revoke(api, admin, other, pass_id).status_code == 404
    assert revoke(api, admin, user, uuid.uuid4()).status_code == 404
    ((*_, revoked_at),) = passes_of(prices, user)
    assert revoked_at is None


@needs_database
def test_a_pass_already_over_cant_be_revoked(staff, fake, prices):
    api, admin = staff
    user = uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    prices.execute(
        "update public.passes set starts_at = starts_at - interval '30 days', "
        "ends_at = ends_at - interval '30 days' where user_id = %s",
        (user,),
    )
    ((pass_id, *_),) = passes_of(prices, user)

    response = revoke(api, admin, user, pass_id)

    assert response.status_code == 409
    assert "over already" in response.json()["detail"]


@needs_database
def test_removing_a_device_frees_its_downloads(staff, fake, prices, items):
    api, admin = staff
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_duo")  # Two devices.
    phone, laptop = new_device(api, user), new_device(api, user, "Laptop")
    for device in (phone, laptop):
        finish(api, claim_of(download(api, movie, user, device)))

    removed = api.delete(
        f"{BILLING}/{user}/devices/{device_id(phone)}", headers=as_user(admin)
    )

    assert removed.status_code == 204, removed.text
    tablet = new_device(api, user, "Tablet")
    # The phone's place is free again; the laptop's is still taken.
    assert download(api, movie, user, tablet).json()["allowance"] == {
        "used": 2,
        "limit": 2,
    }
    refused(download(api, movie, user, laptop), "download_used_on_device")
