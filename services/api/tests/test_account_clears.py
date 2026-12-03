"""Clearing the watch history, the notifications and the download history,
and the download history itself. Migration 0028 and app/account.py.

On a real Postgres with Pesapal faked. Skipped without a local test
Postgres: see tests/db_support.py.
"""

# Fixtures imported from other test files are used as arguments.
# ruff: noqa: F811

import uuid

from tests.db_support import needs_database
from tests.test_database import as_user
from tests.test_download_allowance import claim_of, finish, refused
from tests.test_downloads import download, items  # noqa: F401
from tests.test_passes import (  # noqa: F401
    api,
    catalogue,
    fake,
    grant,
    owner,
    pay,
    prices,
)
from tests.test_subscriptions import new_device

HISTORY = "/api/v1/me/history"
NOTIFICATIONS = "/api/v1/me/notifications"
DOWNLOADS = "/api/v1/me/downloads"


def get(api, path, user):
    response = api.get(path, headers=as_user(user))
    assert response.status_code == 200, response.text
    return response.json()


def clear(api, path, user) -> None:
    response = api.delete(path, headers=as_user(user))
    assert response.status_code == 204, response.text


def watch(api, item_id, user) -> None:
    response = grant(api, item_id, user)
    assert response.status_code == 200, response.text
    response = api.put(
        f"{HISTORY}/{item_id}/position",
        json={"position_seconds": 600, "finished": False},
        headers=as_user(user),
    )
    assert response.status_code == 204, response.text


@needs_database
def test_clearing_needs_a_sign_in(api):
    for path in (HISTORY, NOTIFICATIONS, DOWNLOADS):
        assert api.delete(path).status_code == 401
    assert api.get(DOWNLOADS).status_code == 401


# --- Watch history -------------------------------------------------------------


@needs_database
def test_clearing_history_removes_only_this_viewers(api, fake, prices, items):
    movie, _ = items
    mine, theirs = uuid.uuid4(), uuid.uuid4()
    for user in (mine, theirs):
        pay(api, fake, user)
        watch(api, movie, user)

    clear(api, HISTORY, mine)

    assert get(api, HISTORY, mine) == []
    assert [row["item_id"] for row in get(api, HISTORY, theirs)] == [str(movie)]
    # Where they got to goes too.
    edition = get(api, HISTORY, theirs)[0]["edition"]["id"]
    assert get(api, f"/api/v1/me/editions/{edition}/progress", mine) == []
    # Watching again starts a new history.
    watch(api, movie, mine)
    assert [row["item_id"] for row in get(api, HISTORY, mine)] == [str(movie)]


# --- Notifications -------------------------------------------------------------


@needs_database
def test_clearing_notifications_hides_those_so_far(api, fake, prices):
    mine, theirs = uuid.uuid4(), uuid.uuid4()
    for user in (mine, theirs):
        pay(api, fake, user)
        assert get(api, NOTIFICATIONS, user)["unread"] == 1

    clear(api, NOTIFICATIONS, mine)
    assert get(api, NOTIFICATIONS, mine) == {"notifications": [], "unread": 0}
    assert get(api, NOTIFICATIONS, theirs)["unread"] == 1
    # Clearing again, with nothing there, is fine.
    clear(api, NOTIFICATIONS, mine)

    # A later event shows.
    pay(api, fake, mine, "velora_duo")
    found = get(api, NOTIFICATIONS, mine)
    assert [n["kind"] for n in found["notifications"]] == ["payment_completed"]
    assert found["unread"] == 1


# --- Download history ----------------------------------------------------------


@needs_database
def test_download_history_lists_finished_downloads_on_every_device(
    api, fake, prices, items
):
    movie, other = items
    user, someone = uuid.uuid4(), uuid.uuid4()
    pay(api, fake, user, "velora_duo")
    phone, laptop = new_device(api, user), new_device(api, user, "Laptop")

    assert get(api, DOWNLOADS, user) == []
    finish(api, claim_of(download(api, movie, user, phone)))
    # Started but never sent through: not downloaded.
    claim_of(download(api, other, user, phone))
    finish(api, claim_of(download(api, other, user, laptop)))

    rows = get(api, DOWNLOADS, user)
    assert [(r["item_id"], r["device_label"]) for r in rows] == [
        (str(other), "Laptop"),
        (str(movie), "Phone"),
    ]
    assert rows[1]["edition"]["title"] == "Fast X"
    assert rows[1]["file_title"]
    assert rows[0]["downloaded_at"] >= rows[1]["downloaded_at"]
    assert get(api, DOWNLOADS, someone) == []


@needs_database
def test_a_title_no_longer_published_stays_by_its_file_name(
    api, fake, prices, items, owner, catalogue
):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user)
    finish(api, claim_of(download(api, movie, user, new_device(api, user))))
    owner.execute(
        "update public.editions set status = 'hidden' where id = %s",
        (catalogue["movie"].edition_id,),
    )
    (row,) = get(api, DOWNLOADS, user)
    assert row["edition"] is None
    assert "Fast X" in row["file_title"]


@needs_database
def test_clearing_download_history_keeps_the_allowance(api, fake, prices, items):
    movie, _ = items
    user = uuid.uuid4()
    pay(api, fake, user, "velora_duo")
    phone, laptop = new_device(api, user), new_device(api, user, "Laptop")
    finish(api, claim_of(download(api, movie, user, phone)))

    clear(api, DOWNLOADS, user)
    assert get(api, DOWNLOADS, user) == []

    # Still downloaded on that phone, for the plan's allowance.
    refused(download(api, movie, user, phone), "download_used_on_device")
    # A later download shows.
    finish(api, claim_of(download(api, movie, user, laptop)))
    assert [r["device_label"] for r in get(api, DOWNLOADS, user)] == ["Laptop"]
