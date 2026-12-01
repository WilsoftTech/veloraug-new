"""Admins find any account, with a pass or without: migration 0023.

The database tests need a local test Postgres: see tests/db_support.py.
"""

# The owner fixture and others come from other test files; ruff reads each
# use of them as a parameter as redefining the import.
# ruff: noqa: F811

import logging
import uuid
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from tests.db_support import needs_database
from tests.test_admin import neon_auth
from tests.test_admin_payments import BILLING, admin_api  # noqa: F401
from tests.test_database import as_user
from tests.test_passes import fake, pay, prices  # noqa: F401
from tests.test_viewer import owner  # noqa: F401

USERS = f"{BILLING}/users"


@pytest.fixture
def accounts():
    """Neon Auth accounts made for one test, and removed after it. Call it
    with an email, and optionally a name and how many days ago it joined."""
    made: list[uuid.UUID] = []

    def make(email: str, name: str | None = None, days_ago: int = 0) -> uuid.UUID:
        user = uuid.uuid4()
        with neon_auth() as conn:
            conn.execute(
                'insert into neon_auth."user" (id, name, email, "emailVerified", '
                '"createdAt") values (%s, %s, %s, true, now() - make_interval('
                "days => %s))",
                (user, name, email, days_ago),
            )
        made.append(user)
        return user

    yield make
    if made:
        with neon_auth() as conn:
            conn.execute('delete from neon_auth."user" where id = any(%s)', (made,))


def search(api, admin, **params):
    response = api.get(USERS, params=params, headers=as_user(admin))
    assert response.status_code == 200, response.text
    return response.json()


@needs_database
def test_an_account_that_never_paid_is_found_by_email_name_or_id(admin_api, accounts):
    api, admin = admin_api
    never = accounts("Nakato.Search@example.test", name="Nakato Grace")

    for q in ("nakato.search", "NAKATO.SEARCH@EXAMPLE.TEST", "grace", str(never)):
        found = search(api, admin, q=q)["accounts"]
        assert [a["user_id"] for a in found] == [str(never)], q
    row = search(api, admin, q="nakato")["accounts"][0]
    assert row["contact"] == "N***@example.test"
    assert row["name"] == "Nakato Grace"
    assert row["access"] == "none"
    assert row["plan_name"] is None and row["ends_at"] is None
    assert row["active_devices"] == 0
    assert row["email_verified"] is True and row["banned"] is False

    detail = api.get(f"{USERS}/{never}", headers=as_user(admin))
    assert detail.status_code == 200, detail.text
    body = detail.json()
    assert body["account"]["contact"] == "N***@example.test"
    assert body["account"]["name"] == "Nakato Grace"
    assert body["passes"] == [] and body["payments"] == []


@needs_database
def test_each_account_shows_what_it_has_now(admin_api, fake, accounts):
    api, admin = admin_api
    paid = accounts("paid.one@example.test")
    given = accounts("given.one@example.test")
    pay(api, fake, paid, "velora_duo")
    granted = api.post(
        f"{USERS}/{given}/grants",
        json={"plan_id": "velora_start", "days": 2, "reason": "Outage"},
        headers=as_user(admin),
    )
    assert granted.status_code == 201, granted.text

    found = {
        a["user_id"]: a for a in search(api, admin, q=".one@example.test")["accounts"]
    }
    assert found[str(paid)]["access"] == "paid"
    assert found[str(paid)]["plan_name"] == "Velora Duo"
    assert found[str(given)]["access"] == "free_days"
    ends = datetime.fromisoformat(found[str(given)]["ends_at"])
    assert abs(ends - (datetime.now(UTC) + timedelta(days=2))) < timedelta(minutes=1)


@needs_database
def test_newest_first_paged_and_the_search_is_literal(admin_api, accounts):
    api, admin = admin_api
    old = accounts("page.a@example.test", days_ago=3)
    mid = accounts("page.b@example.test", days_ago=2)
    new = accounts("page.c@example.test", days_ago=1)
    accounts("under_score@example.test")

    first = search(api, admin, q="page.", limit=2)
    assert [a["user_id"] for a in first["accounts"]] == [str(new), str(mid)]
    assert first["has_more"] is True
    rest = search(api, admin, q="page.", limit=2, offset=2)
    assert [a["user_id"] for a in rest["accounts"]] == [str(old)]
    assert rest["has_more"] is False

    # % and _ match only themselves, not any text.
    assert search(api, admin, q="%")["accounts"] == []
    assert [a["contact"] for a in search(api, admin, q="r_s")["accounts"]] == [
        "u***@example.test"
    ]
    assert search(api, admin, q="page_")["accounts"] == []


@needs_database
def test_only_admins_search_and_the_database_agrees(admin_api, accounts, editor_url):
    api, admin = admin_api
    viewer = accounts("viewer.only@example.test")

    for path in (USERS, f"{USERS}/{viewer}"):
        refused = api.get(path, headers=as_user(viewer))
        assert refused.status_code == 403, path

    # The editor role, acting for someone who isn't an admin, gets nothing:
    # neither from the functions nor from Neon Auth's table itself.
    with psycopg.connect(editor_url, autocommit=True) as conn:
        conn.execute("select set_config('app.user_id', %s, false)", (str(viewer),))
        assert (
            conn.execute("select * from public.find_accounts('', 10, 0)").fetchall()
            == []
        )
        assert (
            conn.execute("select * from public.account_by_id(%s)", (viewer,)).fetchall()
            == []
        )
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            conn.execute('select email from neon_auth."user"')


@needs_database
def test_bad_pages_are_refused_and_searches_never_logged(admin_api, accounts, caplog):
    api, admin = admin_api
    accounts("secret.person@example.test")
    for params in ({"limit": 0}, {"limit": 51}, {"offset": -1}, {"q": "x" * 121}):
        response = api.get(USERS, params=params, headers=as_user(admin))
        assert response.status_code == 422, params

    with caplog.at_level(logging.INFO):
        search(api, admin, q="secret.person")
    # The API's own logs: production runs uvicorn with --no-access-log, and
    # the test client's request line is the test's, not the API's.
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("veloraug")]
    assert ours and not any("secret.person" in m for m in ours)
