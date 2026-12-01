"""Free days are for watching only, on their own limits: migration 0024.

An admin's free days let an account watch, never download. A payment's
pass downloads, before or after free days, while it is the one running.
Free days take the device and stream limits in Settings, not their plan's.

On a real Postgres with Pesapal faked. Skipped without a local test
Postgres: see tests/db_support.py.
"""

# Fixtures imported from other test files are used as arguments.
# ruff: noqa: F811

import uuid
from datetime import timedelta

import psycopg
import pytest
from psycopg.types.json import Jsonb

from tests.db_support import migrate, needs_database
from tests.test_database import as_user
from tests.test_downloads import download, items  # noqa: F401
from tests.test_passes import (  # noqa: F401
    api,
    catalogue,
    fake,
    my_pass,
    owner,
    pay,
    prices,
)
from tests.test_subscriptions import new_device, watch


@pytest.fixture
def clean(prices):
    """No free-days settings or grants before or after."""

    def clear():
        prices.execute("delete from public.app_settings where key like 'free_days_%%'")
        prices.execute(
            "delete from public.playback_sessions where pass_id in "
            "(select id from public.passes where grant_id is not null)"
        )
        prices.execute("delete from public.passes where grant_id is not null")
        prices.execute("delete from public.pass_grants")

    clear()
    yield prices
    clear()


def give(conn, user, days=3, plan="velora_duo") -> uuid.UUID:
    """Free days, as an admin's grant_days gives them."""
    (pass_id,) = conn.execute(
        "select public.grant_pass(%s, %s, %s, 'Sorry for the outage', %s)",
        (user, plan, days, uuid.uuid4()),
    ).fetchone()
    return pass_id


def shift_back(conn, user, by: timedelta) -> None:
    """Moves all the account's passes back in time, as if `by` had passed."""
    conn.execute(
        "update public.passes set starts_at = starts_at - %s, "
        "ends_at = ends_at - %s where user_id = %s",
        (by, by, user),
    )


def refused_watch_only(response) -> bool:
    return (
        response.status_code == 403
        and response.json()["detail"]["code"] == "watch_only"
        and "watching only" in response.json()["detail"]["message"]
    )


@needs_database
def test_free_days_watch_but_never_download(api, clean, items):
    movie, _ = items
    user = uuid.uuid4()
    give(clean, user)
    phone = new_device(api, user)

    watching = watch(api, movie, user, phone)
    assert watching.status_code == 200, watching.text
    assert refused_watch_only(download(api, movie, user, phone))
    # Refused before the device is even asked for.
    assert refused_watch_only(download(api, movie, user))

    current = my_pass(api, user)["current"]
    assert current["kind"] == "free_days"
    assert current["can_download"] is False


@needs_database
def test_a_paid_pass_after_free_days_downloads_once_it_starts(api, fake, clean, items):
    movie, _ = items
    user = uuid.uuid4()
    give(clean, user, days=2)
    pay(api, fake, user, "velora_flex")
    phone = new_device(api, user)

    mine = my_pass(api, user)
    assert mine["current"]["kind"] == "free_days"
    assert [(q["kind"], q["can_download"]) for q in mine["queued"]] == [("paid", True)]
    assert refused_watch_only(download(api, movie, user, phone))

    shift_back(clean, user, timedelta(days=2, minutes=1))

    assert my_pass(api, user)["current"]["kind"] == "paid"
    response = download(api, movie, user, phone)
    assert response.status_code == 200, response.text


@needs_database
def test_free_days_after_a_paid_pass_stop_downloads_when_they_start(
    api, fake, clean, items
):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    give(clean, user, days=2)
    phone = new_device(api, user)

    assert download(api, movie, user, phone).status_code == 200

    (paid_days,) = clean.execute(
        "select days from public.payments where user_id = %s", (user,)
    ).fetchone()
    shift_back(clean, user, timedelta(days=paid_days, minutes=1))

    assert my_pass(api, user)["current"]["kind"] == "free_days"
    assert refused_watch_only(download(api, movie, user, phone))
    assert watch(api, movie, user, phone).status_code == 200


@needs_database
def test_free_days_take_the_settings_limits_not_the_plans(api, clean):
    user = uuid.uuid4()
    # Velora Duo allows 2 devices and 2 streams; the default is 1 and 1.
    give(clean, user, plan="velora_duo")
    clean.execute(
        "insert into public.app_settings (key, value) values "
        "('free_days_max_devices', %s), ('free_days_max_streams', %s)",
        (Jsonb(3), Jsonb(2)),
    )
    give(clean, user, plan="velora_start")

    rows = clean.execute(
        """
        select s.plan_id, s.max_devices, s.max_streams, s.can_download,
          g.max_devices, g.max_streams
        from public.passes s join public.pass_grants g on g.id = s.grant_id
        where s.user_id = %s order by s.starts_at
        """,
        (user,),
    ).fetchall()
    assert rows == [
        ("velora_duo", 1, 1, False, 1, 1),
        ("velora_start", 3, 2, False, 3, 2),
    ]
    current = my_pass(api, user)["current"]
    assert (current["max_devices"], current["max_streams"]) == (1, 1)


@needs_database
def test_the_settings_are_checked(clean):
    from app import app_settings

    for bad in (0, 4, "2", True):
        with pytest.raises(app_settings.SettingErrors):
            app_settings.write(clean, {"free_days_max_devices": bad}, uuid.uuid4())
    assert app_settings.read(clean)["free_days_max_devices"] == 1
    assert app_settings.read(clean)["free_days_max_streams"] == 1


@needs_database
def test_the_database_keeps_downloads_to_payments(api, fake, clean, app_url):
    user = uuid.uuid4()
    pay(api, fake, user, "velora_flex")
    granted = give(clean, user)

    assert clean.execute(
        "select payment_id is not null, can_download from public.passes "
        "where user_id = %s order by starts_at",
        (user,),
    ).fetchall() == [(True, True), (False, False)]

    # Even the owner can't make free days download.
    with pytest.raises(psycopg.errors.CheckViolation):
        clean.execute(
            "update public.passes set can_download = true where id = %s", (granted,)
        )
    # And a grant's pass can't claim limits other than its grant's.
    (grant_id,) = clean.execute(
        "select grant_id from public.passes where id = %s", (granted,)
    ).fetchone()
    clean.execute("delete from public.passes where id = %s", (granted,))
    with pytest.raises(psycopg.errors.CheckViolation):
        clean.execute(
            "insert into public.passes (user_id, grant_id, starts_at, ends_at, "
            "plan_id, max_devices, max_streams) select user_id, id, now(), "
            "now() + make_interval(days => days), plan_id, 3, 3 "
            "from public.pass_grants where id = %s",
            (grant_id,),
        )
    # The API's role can't change the flag at all.
    with psycopg.connect(app_url, autocommit=True) as conn:
        conn.execute("select set_config('app.user_id', %s, false)", (str(user),))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "update public.passes set can_download = false where user_id = %s",
                (user,),
            )


@needs_database
def test_grants_made_before_0024_become_watch_only_and_keep_their_limits(
    owner_url, clean
):
    user = uuid.uuid4()
    migrate(owner_url, "0023", down=True)
    try:
        # 0018's grant_pass: the plan's limits, Velora Duo's 2 and 2.
        give(clean, user, plan="velora_duo")
    finally:
        migrate(owner_url)

    assert clean.execute(
        """
        select s.can_download, s.max_devices, s.max_streams,
          g.max_devices, g.max_streams
        from public.passes s join public.pass_grants g on g.id = s.grant_id
        where s.user_id = %s
        """,
        (user,),
    ).fetchall() == [(False, 2, 2, 2, 2)]


@needs_database
def test_admins_see_the_flag_and_each_grants_limits(app_url, editor_url, fake, clean):
    from fastapi.testclient import TestClient

    from tests.db_support import clear_admins
    from tests.test_passes import make_api

    admin, user = uuid.uuid4(), uuid.uuid4()
    clear_admins(clean)
    clean.execute("insert into public.admins (user_id) values (%s)", (admin,))
    try:
        with TestClient(make_api(app_url, fake, editor_url)) as admin_api:
            given = admin_api.post(
                f"/api/v1/admin/billing/users/{user}/grants",
                json={"plan_id": "velora_duo", "days": 2, "reason": "Outage"},
                headers=as_user(admin),
            )
            assert given.status_code == 201, given.text
            assert given.json()["can_download"] is False
            assert given.json()["max_devices"] == 1

            detail = admin_api.get(
                f"/api/v1/admin/billing/users/{user}", headers=as_user(admin)
            ).json()
            assert [p["can_download"] for p in detail["passes"]] == [False]
            assert [(g["max_devices"], g["max_streams"]) for g in detail["grants"]] == [
                (1, 1)
            ]
    finally:
        clear_admins(clean)
