"""Gift vouchers: made by admins, emailed with Resend, redeemed once.
Migration 0025 and app/vouchers.py.

On a real Postgres with Pesapal and Resend faked. Skipped without a local
test Postgres: see tests/db_support.py.
"""

# Fixtures imported from other test files are used as arguments.
# ruff: noqa: F811

import json
import logging
import re
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient

from app import vouchers
from app.db import Database
from app.mailer import Mailer
from app.main import create_app
from app.playback import Granter
from tests.db_support import clear_admins, needs_database
from tests.test_admin import neon_auth
from tests.test_database import FakeVerifier, as_user
from tests.test_downloads import download, items  # noqa: F401
from tests.test_passes import (  # noqa: F401
    catalogue,
    fake,
    my_pass,
    owner,
    pay,
    prices,
    settings,
)
from tests.test_subscriptions import new_device
from tests.test_viewer import GATEWAY, KEY

VOUCHERS = "/api/v1/admin/billing/vouchers"
GIFTS = "/api/v1/me/gifts"
APP = "https://app.veloraug.test"
SENDER = "VeloraUG <gifts@veloraug.test>"


class FakeResend:
    """Resend's /emails: records each email; `fail` answers 500 instead."""

    def __init__(self) -> None:
        self.sent: list[dict] = []
        self.keys: list[str] = []
        self.fail = False
        self.lock = threading.Lock()

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        assert request.url.path == "/emails"
        assert request.headers["Authorization"] == "Bearer re_test"
        if self.fail:
            return httpx2.Response(500, json={"message": "down"})
        with self.lock:
            self.sent.append(json.loads(request.content))
            self.keys.append(request.headers["Idempotency-Key"])
        return httpx2.Response(200, json={"id": f"email-{len(self.sent)}"})

    def code_for(self, address: str) -> str:
        """The code in the last email to this address."""
        email = [e for e in self.sent if e["to"] == [address]][-1]
        return re.search(r"code there: ([A-Z0-9-]{14})", email["text"]).group(1)


@pytest.fixture
def resend():
    return FakeResend()


def make(app_url, editor_url, fake, resend, *, email=True):
    return create_app(
        settings=settings(public_app_url=APP, email_from=SENDER),
        token_verifier=FakeVerifier(),
        database=Database(app_url),
        editor_database=Database(editor_url),
        granter=Granter(key=KEY.encode(), gateway_url=GATEWAY),
        pesapal=fake.client(),
        mailer=Mailer("re_test", SENDER, transport=httpx2.MockTransport(resend.handle))
        if email
        else None,
    )


@pytest.fixture
def world(app_url, editor_url, fake, prices, resend):
    """The API with an admin, and accounts made in Neon Auth by email.
    Answers (client, admin, account maker)."""
    admin = uuid.uuid4()
    clear_admins(prices)
    prices.execute("insert into public.admins (user_id) values (%s)", (admin,))
    prices.execute("delete from public.app_settings where key like 'free_days_%%'")
    made: list[uuid.UUID] = []

    def account(email: str) -> uuid.UUID:
        user = uuid.uuid4()
        with neon_auth() as conn:
            conn.execute(
                'insert into neon_auth."user" (id, email, "emailVerified") '
                "values (%s, %s, true)",
                (user, email),
            )
        made.append(user)
        return user

    try:
        with TestClient(make(app_url, editor_url, fake, resend)) as client:
            yield client, admin, account
    finally:
        clear_admins(prices)
        with neon_auth() as conn:
            conn.execute('delete from neon_auth."user" where id = any(%s)', (made,))


def give(api, admin, users, **changes):
    body = {"user_ids": [str(u) for u in users], "plan_id": "velora_duo", "days": 5}
    response = api.post(VOUCHERS, json=body | changes, headers=as_user(admin))
    assert response.status_code == 201, response.text
    return response.json()


def redeem_code(api, user, code):
    return api.post(f"{GIFTS}/redeem", json={"code": code}, headers=as_user(user))


def redeem_id(api, user, voucher_id):
    return api.post(f"{GIFTS}/{voucher_id}/redeem", headers=as_user(user))


def refusal(response) -> str | None:
    detail = response.json().get("detail")
    return detail.get("code") if isinstance(detail, dict) else None


# --- Codes ---------------------------------------------------------------------


def test_codes_are_long_plain_and_forgiving_to_type():
    codes = {vouchers.new_code() for _ in range(200)}
    assert len(codes) == 200
    for code in codes:
        assert len(code) == 12 and not set(code) & set("01IO")
    code = "ABCD2345WXYZ"
    assert vouchers.shown(code) == "ABCD-2345-WXYZ"
    assert vouchers.normal(" abcd-2345 wxyz ") == code
    for bad in ("ABCD-2345-WXY", "ABCD-2345-WXYO", "", "ABCD2345WXYZ1"):
        assert vouchers.normal(bad) is None


def test_the_email_has_both_parts_and_escapes_the_note():
    email = vouchers.letter(
        code="ABCD2345WXYZ",
        days=1,
        plan_name="Velora Duo",
        redeem_by=datetime(2027, 1, 5, 20, 0, tzinfo=UTC),
        note="<b>Thanks</b> & welcome",
        app_url=APP,
    )
    assert email.subject == "A gift for you: 1 day of VeloraUG"
    assert "ABCD-2345-WXYZ" in email.text and "ABCD-2345-WXYZ" in email.html
    assert f"{APP}/?gift=ABCD2345WXYZ" in email.text
    assert f'href="{APP}/?gift=ABCD2345WXYZ"' in email.html
    # 20:00 UTC is 23:00 in Kampala, the same day.
    assert "5 January 2027" in email.text
    assert "&lt;b&gt;Thanks&lt;/b&gt; &amp; welcome" in email.html
    assert "<b>Thanks</b>" not in email.html
    assert "watching only" in email.text


# --- Making and emailing ------------------------------------------------------


@needs_database
def test_vouchers_are_made_for_each_account_and_emailed(world, resend, prices):
    api, admin, account = world
    one, two = account("one@example.test"), account("two@example.test")

    made = give(api, admin, [one, two, one], note="Thanks for watching")

    assert sorted(v["user_id"] for v in made) == sorted([str(one), str(two)])
    assert {v["contact"] for v in made} == {"o***@example.test", "t***@example.test"}
    for voucher in made:
        assert voucher["state"] == "available"
        assert (voucher["max_devices"], voucher["max_streams"]) == (1, 1)
        assert voucher["days"] == 5
        redeem_by = datetime.fromisoformat(voucher["redeem_by"])
        assert abs(redeem_by - (datetime.now(UTC) + timedelta(days=30))) < timedelta(
            minutes=1
        )
    assert sorted(e["to"][0] for e in resend.sent) == [
        "one@example.test",
        "two@example.test",
    ]
    assert all(e["from"] == SENDER for e in resend.sent)
    assert "Thanks for watching" in resend.sent[0]["text"]
    listed = api.get(VOUCHERS, headers=as_user(admin)).json()
    assert {v["email_state"] for v in listed} == {"sent"}
    # Only the code's hash is kept: no email's code is in the database.
    hashes = [
        r[0] for r in prices.execute("select code_hash from public.vouchers").fetchall()
    ]
    for address in ("one@example.test", "two@example.test"):
        code = resend.code_for(address).replace("-", "")
        assert vouchers.code_hash(code) in [bytes(h) for h in hashes]
        assert code.encode() not in b"".join(bytes(h) for h in hashes)


@needs_database
def test_limits_come_from_settings_unless_chosen(world, prices):
    api, admin, account = world
    user = account("limits@example.test")
    prices.execute(
        "insert into public.app_settings (key, value) "
        "values ('free_days_max_devices', '2')"
    )

    (default,) = give(api, admin, [user])
    (chosen,) = give(api, admin, [user], max_devices=3, max_streams=2)

    assert (default["max_devices"], default["max_streams"]) == (2, 1)
    assert (chosen["max_devices"], chosen["max_streams"]) == (3, 2)


@needs_database
def test_bad_vouchers_are_refused(world):
    api, admin, account = world
    user = account("refused@example.test")
    for body in (
        {"user_ids": [], "plan_id": "velora_duo", "days": 5},
        {"user_ids": [str(user)], "plan_id": "velora_duo", "days": 0},
        {"user_ids": [str(user)], "plan_id": "velora_duo", "days": 91},
        {"user_ids": [str(user)], "plan_id": "velora_duo", "days": 5, "max_devices": 4},
        {"user_ids": [str(uuid.uuid4())] * 51, "plan_id": "velora_duo", "days": 5},
    ):
        response = api.post(VOUCHERS, json=body, headers=as_user(admin))
        assert response.status_code == 422, body
    nobody = api.post(
        VOUCHERS,
        json={
            "user_ids": [str(user), str(uuid.uuid4())],
            "plan_id": "velora_duo",
            "days": 5,
        },
        headers=as_user(admin),
    )
    assert nobody.status_code == 404
    assert "1 of the accounts" in nobody.json()["detail"]
    no_plan = api.post(
        VOUCHERS,
        json={"user_ids": [str(user)], "plan_id": "no_plan", "days": 5},
        headers=as_user(admin),
    )
    assert no_plan.status_code == 404
    assert api.get(VOUCHERS, headers=as_user(admin)).json() == []


@needs_database
def test_only_admins_make_or_see_vouchers(world):
    api, admin, account = world
    user = account("viewer@example.test")
    (voucher,) = give(api, admin, [user])
    for method, path in (
        ("POST", VOUCHERS),
        ("GET", VOUCHERS),
        ("POST", f"{VOUCHERS}/{voucher['id']}/resend"),
        ("POST", f"{VOUCHERS}/{voucher['id']}/revoke"),
    ):
        response = api.request(
            method,
            path,
            json={"user_ids": [str(user)], "plan_id": "velora_duo", "days": 5},
            headers=as_user(user),
        )
        assert response.status_code == 403, path


# --- Redeeming ---------------------------------------------------------------


@needs_database
def test_the_emailed_code_redeems_once_for_its_own_account(world, resend, items):
    api, admin, account = world
    user, other = account("gift@example.test"), account("other@example.test")
    give(api, admin, [user])
    code = resend.code_for("gift@example.test")

    assert redeem_code(api, other, code).status_code == 404
    response = redeem_code(api, user, code.lower().replace("-", " "))

    assert response.status_code == 200, response.text
    made = response.json()["entitlement"]
    assert made["kind"] == "gift" and made["can_download"] is False
    starts = datetime.fromisoformat(made["starts_at"])
    assert datetime.fromisoformat(made["ends_at"]) - starts == timedelta(days=5)
    assert (made["max_devices"], made["max_streams"]) == (1, 1)
    assert my_pass(api, user)["current"]["kind"] == "gift"

    again = redeem_code(api, user, code)
    assert again.status_code == 409 and refusal(again) == "redeemed"
    (gift,) = api.get(GIFTS, headers=as_user(user)).json()
    assert gift["state"] == "redeemed"
    assert api.get(GIFTS, headers=as_user(other)).json() == []

    # Watch-only, as free days are.
    phone = new_device(api, user)
    refused = download(api, items[0], user, phone)
    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "watch_only"


@needs_database
def test_a_tap_redeems_without_the_code_and_queues_after_a_paid_pass(
    world, fake, prices
):
    api, admin, account = world
    user, other = account("tap@example.test"), account("tap.other@example.test")
    pay(api, fake, user, "velora_flex")
    (voucher,) = give(api, admin, [user], days=3)

    assert redeem_id(api, other, voucher["id"]).status_code == 404
    response = redeem_id(api, user, voucher["id"])

    assert response.status_code == 200, response.text
    (paid_end,) = prices.execute(
        "select ends_at from public.passes where user_id = %s "
        "and payment_id is not null",
        (user,),
    ).fetchone()
    made = response.json()["entitlement"]
    assert datetime.fromisoformat(made["starts_at"]) == paid_end
    mine = my_pass(api, user)
    assert mine["current"]["kind"] == "paid"
    assert [q["kind"] for q in mine["queued"]] == ["gift"]


@needs_database
def test_expired_and_revoked_vouchers_cant_be_redeemed(world, prices):
    api, admin, account = world
    user = account("late@example.test")
    late, withdrawn = give(api, admin, [user]) + give(api, admin, [user])
    prices.execute(
        "update public.vouchers set created_at = now() - interval '40 days', "
        "redeem_by = now() - interval '1 minute' where id = %s",
        (late["id"],),
    )
    revoked = api.post(f"{VOUCHERS}/{withdrawn['id']}/revoke", headers=as_user(admin))
    assert revoked.status_code == 200 and revoked.json()["state"] == "revoked"

    expired = redeem_id(api, user, late["id"])
    assert expired.status_code == 409 and refusal(expired) == "expired"
    gone = redeem_id(api, user, withdrawn["id"])
    assert gone.status_code == 409 and refusal(gone) == "revoked"
    assert {g["state"] for g in api.get(GIFTS, headers=as_user(user)).json()} == {
        "expired",
        "revoked",
    }
    # Neither made a pass, and neither can be revoked or resent now.
    assert my_pass(api, user)["current"] is None
    again = api.post(f"{VOUCHERS}/{withdrawn['id']}/revoke", headers=as_user(admin))
    assert again.status_code == 409
    resend = api.post(f"{VOUCHERS}/{late['id']}/resend", headers=as_user(admin))
    assert resend.status_code == 409


@needs_database
def test_a_redeemed_voucher_cant_be_revoked(world):
    api, admin, account = world
    user = account("kept@example.test")
    (voucher,) = give(api, admin, [user])
    assert redeem_id(api, user, voucher["id"]).status_code == 200

    refused = api.post(f"{VOUCHERS}/{voucher['id']}/revoke", headers=as_user(admin))

    assert refused.status_code == 409
    assert "revoke its pass" in refused.json()["detail"]
    assert my_pass(api, user)["current"]["kind"] == "gift"

    # Its pass is what an admin revokes instead.
    billing = f"/api/v1/admin/billing/users/{user}"
    (gift,) = api.get(billing, headers=as_user(admin)).json()["passes"]
    revoked = api.post(f"{billing}/passes/{gift['id']}/revoke", headers=as_user(admin))
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["source"] == "gift"
    assert my_pass(api, user)["current"] is None


@needs_database
def test_redeeming_at_once_makes_one_pass(world, prices):
    api, admin, account = world
    user = account("race@example.test")
    (voucher,) = give(api, admin, [user])

    with ThreadPoolExecutor(6) as pool:
        answers = list(
            pool.map(lambda _: redeem_id(api, user, voucher["id"]), range(6))
        )

    assert sorted(a.status_code for a in answers) == [200] + [409] * 5
    (count,) = prices.execute(
        "select count(*) from public.passes where voucher_id = %s", (voucher["id"],)
    ).fetchone()
    assert count == 1


@needs_database
def test_guessing_codes_is_limited(world):
    api, _, account = world
    user = account("guess@example.test")
    answers = [
        redeem_code(api, user, vouchers.shown(vouchers.new_code())).status_code
        for _ in range(11)
    ]
    assert answers == [404] * 10 + [429]


# --- Emails that fail, and resending --------------------------------------------


@needs_database
def test_a_failed_email_leaves_the_gift_usable_and_is_tried_again(
    world, resend, prices
):
    api, admin, account = world
    user = account("later@example.test")
    resend.fail = True
    (voucher,) = give(api, admin, [user])

    (listed,) = api.get(VOUCHERS, headers=as_user(admin)).json()
    assert listed["email_state"] == "failed" and listed["email_attempts"] == 1
    (gift,) = api.get(GIFTS, headers=as_user(user)).json()
    assert gift["state"] == "available"

    # Not tried again within 10 minutes; then it is, as an admin looks.
    resend.fail = False
    api.get(VOUCHERS, headers=as_user(admin))
    assert resend.sent == []
    prices.execute(
        "update public.vouchers set email_tried_at = now() - interval '11 minutes'"
    )
    api.get(VOUCHERS, headers=as_user(admin))
    assert [e["to"] for e in resend.sent] == [["later@example.test"]]
    (listed,) = api.get(VOUCHERS, headers=as_user(admin)).json()
    assert listed["email_state"] == "sent" and listed["email_attempts"] == 2
    assert (
        redeem_code(api, user, resend.code_for("later@example.test")).status_code == 200
    )


@needs_database
def test_resending_gives_a_new_code_and_the_old_one_stops(world, resend):
    api, admin, account = world
    user = account("resend@example.test")
    (voucher,) = give(api, admin, [user])
    old = resend.code_for("resend@example.test")

    response = api.post(f"{VOUCHERS}/{voucher['id']}/resend", headers=as_user(admin))

    assert response.status_code == 200, response.text
    assert response.json()["email_attempts"] == 2
    new = resend.code_for("resend@example.test")
    assert new != old
    assert len(set(resend.keys)) == 2
    assert redeem_code(api, user, old).status_code == 404
    assert redeem_code(api, user, new).status_code == 200


@needs_database
def test_without_email_vouchers_still_work_and_resending_says_why(
    app_url, editor_url, fake, prices, resend
):
    admin, user = uuid.uuid4(), uuid.uuid4()
    clear_admins(prices)
    prices.execute("insert into public.admins (user_id) values (%s)", (admin,))
    with neon_auth() as conn:
        conn.execute(
            'insert into neon_auth."user" (id, email, "emailVerified") '
            "values (%s, 'quiet@example.test', true)",
            (user,),
        )
    try:
        app = make(app_url, editor_url, fake, resend, email=False)
        with TestClient(app) as api:
            (voucher,) = give(api, admin, [user])
            assert voucher["email_state"] == "pending"
            resent = api.post(
                f"{VOUCHERS}/{voucher['id']}/resend", headers=as_user(admin)
            )
            assert resent.status_code == 503
            assert redeem_id(api, user, voucher["id"]).status_code == 200
    finally:
        clear_admins(prices)
        with neon_auth() as conn:
            conn.execute('delete from neon_auth."user" where id = %s', (user,))


# --- Around the voucher ---------------------------------------------------------


@needs_database
def test_the_viewer_is_notified_and_admins_see_gift_passes(world):
    api, admin, account = world
    user = account("notified@example.test")
    (voucher,) = give(api, admin, [user])

    notes = api.get("/api/v1/me/notifications", headers=as_user(user)).json()
    assert [n["kind"] for n in notes["notifications"]] == ["gift_received"]
    assert notes["notifications"][0]["plan_name"] == "Velora Duo"

    redeem_id(api, user, voucher["id"])
    detail = api.get(
        f"/api/v1/admin/billing/users/{user}", headers=as_user(admin)
    ).json()
    (gift_pass,) = detail["passes"]
    assert gift_pass["voucher_id"] == voucher["id"]
    assert gift_pass["can_download"] is False
    found = api.get(
        "/api/v1/admin/billing/users",
        params={"q": "notified@"},
        headers=as_user(admin),
    ).json()["accounts"]
    assert [a["access"] for a in found] == ["gift"]
    own = api.get(
        VOUCHERS, params={"user_id": str(user)}, headers=as_user(admin)
    ).json()
    assert [v["state"] for v in own] == ["redeemed"]
    redeemed = api.get(
        VOUCHERS, params={"state": "available"}, headers=as_user(admin)
    ).json()
    assert redeemed == []


@needs_database
def test_codes_and_addresses_are_never_logged(world, resend, caplog):
    api, admin, account = world
    user = account("private@example.test")
    with caplog.at_level(logging.DEBUG):
        give(api, admin, [user])
        code = resend.code_for("private@example.test")
        redeem_code(api, user, code)
    ours = " ".join(
        r.getMessage() for r in caplog.records if r.name.startswith("veloraug")
    )
    assert ours
    assert code not in ours and code.replace("-", "") not in ours
    assert "private@example.test" not in ours


@needs_database
def test_the_api_roles_cant_redeem_or_read_codes_another_way(
    world, app_url, editor_url
):
    import psycopg

    api, admin, account = world
    user = account("direct@example.test")
    (voucher,) = give(api, admin, [user])
    with psycopg.connect(app_url, autocommit=True) as conn:
        conn.execute("select set_config('app.user_id', %s, false)", (str(user),))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute("select code_hash from public.vouchers")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "update public.vouchers set redeemed_at = now() where id = %s",
                (voucher["id"],),
            )
    with psycopg.connect(editor_url, autocommit=True) as conn:
        conn.execute("select set_config('app.user_id', %s, false)", (str(admin),))
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "update public.vouchers set redeemed_at = now() where id = %s",
                (voucher["id"],),
            )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute(
                "select * from public.redeem_voucher(%s, null)", (voucher["id"],)
            )
