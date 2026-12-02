"""Reusing a published title's details and artwork, Phase 2: movies and
series, the extras only when ticked, what the title has kept unless
replaced, and shared images and details surviving the donor's deletion.

The database tests need a local test Postgres: see tests/db_support.py.
"""

# The owner, admin, api and tmdb fixtures come from test_admin; ruff reads
# each use of them as a parameter as redefining the import.
# ruff: noqa: F811

import pytest

from app.admin_catalogue import set_categories
from tests.db_support import needs_database
from tests.test_admin import admin, api, draft, edition, owner, ready, tmdb  # noqa: F401
from tests.test_admin_library import viewer_sees
from tests.test_database import as_user
from tests.test_discovery import title
from tests.test_viewer import vj

ADMIN = "/api/v1/admin"


def donor(owner, name, *, vj_id, kind="movie", categories=("Kids",)):
    """A published title with its own uploaded poster and backdrop, its own
    description and trailer, and categories. Its ID, poster and backdrop."""
    edition_id = title(owner, name, vj_id=vj_id, kind=kind)
    poster = f"posters/{edition_id}/{'p' * 22}.jpg"
    backdrop = f"posters/{edition_id}/{'b' * 22}.jpg"
    owner.execute(
        """
        update public.editions set poster_path = %s, backdrop_path = %s,
          overview = 'In Luganda.', trailer_key = 'own123XYZ'
        where id = %s
        """,
        (poster, backdrop, edition_id),
    )
    set_categories(owner, edition_id, list(categories))
    return edition_id, poster, backdrop


def reuse(api, admin, edition_id, donor_id, **choices):
    return api.put(
        f"{ADMIN}/editions/{edition_id}/source",
        json={"reuse": {"edition_id": str(donor_id), **choices}},
        headers=as_user(admin),
    )


def source_of(owner, edition_id):
    return owner.execute(
        "select source_id from public.editions where id = %s", (edition_id,)
    ).fetchone()[0]


def sources(owner):
    return owner.execute("select count(*) from public.sources").fetchone()[0]


# --- Movies -----------------------------------------------------------------------


@needs_database
def test_a_movie_shares_the_details_poster_and_backdrop_only(api, admin, owner):
    junior = vj(owner, "VJ Junior")
    first, poster, backdrop = donor(owner, "Kattalan 1", vj_id=junior)
    made = draft(api, admin, title="Kattalan 2")
    before = sources(owner)

    response = reuse(api, admin, made["edition_id"], first)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["poster_path"] == poster
    assert body["backdrop_path"] == backdrop
    assert body["backdrop_url"].endswith(f"/i/{backdrop}")
    assert body["source_title"] == "Kattalan 1"
    # Nothing extra was ticked.
    assert body["overview"] is None
    assert body["trailer_key"] is None
    assert body["categories"] == []
    # The film's next part: its VJ, as before.
    assert body["vj_id"] == str(junior)
    # The same details row, not a copy.
    assert source_of(owner, made["edition_id"]) == source_of(owner, first)
    assert sources(owner) == before
    assert body["shared_with"] == 1
    assert edition(api, admin, first)["shared_with"] == 1


@needs_database
def test_ticked_extras_are_copied_too(api, admin, owner):
    first, _, _ = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))
    made = draft(api, admin, title="Kattalan 2")

    body = reuse(
        api,
        admin,
        made["edition_id"],
        first,
        copy_overview=True,
        copy_trailer=True,
        copy_categories=True,
    ).json()

    assert body["overview"] == "In Luganda."
    assert body["trailer_key"] == "own123XYZ"
    assert body["categories"] == ["Kids"]


@needs_database
def test_what_the_title_has_is_kept_unless_replaced(api, admin, owner):
    first, poster, _ = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))
    made = draft(api, admin, title="Kattalan 2")
    edition_id = made["edition_id"]
    own = f"posters/{edition_id}/{'o' * 22}.jpg"
    headers = as_user(admin)
    api.put(
        f"{ADMIN}/editions/{edition_id}/source",
        json={"manual": {"title": "K"}},
        headers=headers,
    )
    api.put(
        f"{ADMIN}/editions/{edition_id}/poster", json={"path": own}, headers=headers
    )
    api.patch(
        f"{ADMIN}/editions/{edition_id}", json={"overview": "Mine."}, headers=headers
    )
    api.put(
        f"{ADMIN}/editions/{edition_id}/categories",
        json={"names": ["Action"]},
        headers=headers,
    )
    ticked = {"copy_overview": True, "copy_categories": True}

    kept = reuse(api, admin, edition_id, first, **ticked).json()

    assert kept["poster_path"] == own
    assert kept["overview"] == "Mine."
    assert kept["categories"] == ["Action"]
    assert kept["source_title"] == "Kattalan 1"

    replaced = reuse(api, admin, edition_id, first, replace=True, **ticked).json()

    assert replaced["poster_path"] == poster
    assert replaced["overview"] == "In Luganda."
    assert replaced["categories"] == ["Kids"]


@needs_database
def test_replace_never_clears_what_the_donor_lacks(api, admin, owner):
    plain = title(owner, "Plain", vj_id=vj(owner, "VJ Junior"))
    made = draft(api, admin, title="Plain 2")
    edition_id = made["edition_id"]
    headers = as_user(admin)
    api.put(
        f"{ADMIN}/editions/{edition_id}/source",
        json={"manual": {"title": "P"}},
        headers=headers,
    )
    api.patch(
        f"{ADMIN}/editions/{edition_id}", json={"overview": "Mine."}, headers=headers
    )

    body = reuse(api, admin, edition_id, plain, copy_overview=True, replace=True).json()

    assert body["overview"] == "Mine."


@needs_database
def test_the_first_way_still_works_with_nothing_extra(api, admin, owner):
    first, poster, backdrop = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))
    made = draft(api, admin, title="Kattalan 2")

    response = api.put(
        f"{ADMIN}/editions/{made['edition_id']}/source",
        json={"reuse_edition_id": str(first)},
        headers=as_user(admin),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["poster_path"], body["backdrop_path"]) == (poster, backdrop)
    assert body["overview"] is None
    both = api.put(
        f"{ADMIN}/editions/{made['edition_id']}/source",
        json={"reuse_edition_id": str(first), "reuse": {"edition_id": str(first)}},
        headers=as_user(admin),
    )
    assert both.status_code == 400


# --- Series -----------------------------------------------------------------------


@needs_database
def test_another_vjs_series_shares_details_and_keeps_its_own_vj(api, admin, owner):
    emmy, junior = vj(owner, "VJ Emmy"), vj(owner, "VJ Junior")
    kabaka, poster, backdrop = donor(owner, "Kabaka", vj_id=emmy, kind="series")
    made = draft(api, admin, kind="series", title="Kabaka", season=1, episode=1)
    edition_id = made["edition_id"]
    headers = as_user(admin)
    api.put(
        f"{ADMIN}/editions/{edition_id}/credit",
        json={"vj_id": str(junior)},
        headers=headers,
    )

    response = reuse(api, admin, edition_id, kabaka)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["vj_id"] == str(junior)
    assert (body["poster_path"], body["backdrop_path"]) == (poster, backdrop)
    assert body["missing"] == ["a ready video"]
    ready(owner, made["item_id"])
    assert (
        api.post(f"{ADMIN}/editions/{edition_id}/publish", headers=headers).status_code
        == 200
    )
    seen = viewer_sees(api, edition_id)
    assert seen["backdrop_url"].endswith(f"/i/{backdrop}")
    assert seen["poster_url"].endswith(f"/i/{poster}")


@needs_database
def test_the_same_vj_cant_have_the_same_series_twice(api, admin, owner):
    emmy = vj(owner, "VJ Emmy")
    kabaka, _, _ = donor(owner, "Kabaka", vj_id=emmy, kind="series")
    made = draft(api, admin, kind="series", title="Kabaka", season=1, episode=1)
    api.put(
        f"{ADMIN}/editions/{made['edition_id']}/credit",
        json={"vj_id": str(emmy)},
        headers=as_user(admin),
    )

    response = reuse(api, admin, made["edition_id"], kabaka)

    assert response.status_code == 400
    assert "already has an edition" in response.json()["detail"]
    assert edition(api, admin, made["edition_id"])["details_from"] is None


# --- Refused ----------------------------------------------------------------------


@needs_database
@pytest.mark.parametrize("state", ["draft", "hidden", "test", "deleted"])
def test_only_a_published_title_can_be_reused(api, admin, owner, state):
    first, _, _ = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))
    change = {
        "draft": "status = 'draft'",
        "hidden": "status = 'hidden'",
        "test": "test = true",
        "deleted": "deleted_at = now()",
    }[state]
    owner.execute(f"update public.editions set {change} where id = %s", (first,))
    made = draft(api, admin, title="Kattalan 2")

    response = reuse(api, admin, made["edition_id"], first)

    assert response.status_code == 404, response.text
    found = api.get(
        f"{ADMIN}/published-titles", params={"q": "Kattalan"}, headers=as_user(admin)
    )
    assert found.json() == []


@needs_database
def test_a_movie_and_a_series_cant_share(api, admin, owner):
    series, _, _ = donor(owner, "Kabaka", vj_id=vj(owner, "VJ Emmy"), kind="series")
    made = draft(api, admin, title="Kabaka the film")

    response = reuse(api, admin, made["edition_id"], series)

    assert response.status_code == 400
    assert "series" in response.json()["detail"]


@needs_database
def test_a_title_cant_reuse_itself(api, admin, owner):
    first, _, _ = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))

    assert reuse(api, admin, first, first).status_code == 400


@needs_database
def test_another_titles_image_cant_be_sent_directly(api, admin, owner):
    first, poster, backdrop = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))
    made = draft(api, admin, title="Kattalan 2")
    url = f"{ADMIN}/editions/{made['edition_id']}"
    headers = as_user(admin)
    api.put(f"{url}/source", json={"manual": {"title": "K"}}, headers=headers)

    assert (
        api.put(f"{url}/poster", json={"path": poster}, headers=headers).status_code
        == 400
    )
    assert (
        api.patch(url, json={"backdrop_path": backdrop}, headers=headers).status_code
        == 400
    )


# --- Finding them -----------------------------------------------------------------


@needs_database
def test_published_titles_are_found_by_kind_with_their_extras(api, admin, owner):
    emmy = vj(owner, "VJ Emmy")
    movie, poster, _ = donor(owner, "Kabaka", vj_id=emmy)
    series, _, _ = donor(owner, "Kabaka", vj_id=emmy, kind="series", categories=())
    headers = as_user(admin)

    found = api.get(f"{ADMIN}/published-titles", params={"q": "kab"}, headers=headers)

    assert found.status_code == 200, found.text
    by_kind = {t["kind"]: t for t in found.json()}
    assert by_kind["movie"]["id"] == str(movie)
    assert by_kind["movie"]["poster_url"].endswith(f"/i/{poster}")
    assert by_kind["movie"]["vj_name"] == "VJ Emmy"
    assert by_kind["movie"]["first_episode"] is None
    assert by_kind["movie"]["categories"] == ["Kids"]
    assert by_kind["series"]["first_episode"] == [1, 1]
    assert by_kind["series"]["has_overview"] is True
    assert by_kind["series"]["has_trailer"] is True
    assert by_kind["series"]["has_backdrop"] is True
    only = api.get(
        f"{ADMIN}/published-titles",
        params={"q": "kab", "kind": "series", "exclude": str(series)},
        headers=headers,
    )
    assert only.json() == []
    assert (
        api.get(
            f"{ADMIN}/published-titles", params={"q": "k"}, headers=headers
        ).status_code
        == 422
    )


# --- Shared, and deleting the donor -----------------------------------------------


@needs_database
def test_deleting_the_donor_leaves_the_borrower_whole(api, admin, owner):
    first, poster, backdrop = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))
    second = title(owner, "Kattalan 2", vj_id=vj(owner, "VJ Emmy"))
    reuse(api, admin, second, first, replace=True)
    shared = source_of(owner, first)

    response = api.delete(
        f"{ADMIN}/editions/{first}",
        params={"published": "true"},
        headers=as_user(admin),
    )
    assert response.status_code == 200, response.text
    owner.execute(
        """
        update public.media_originals o set state = 'removed'
        from public.items i where o.item_id = i.id and i.edition_id = %s
        """,
        (first,),
    )
    owner.execute("select public.purge_deleted_editions()")

    assert (
        owner.execute(
            "select count(*) from public.editions where id = %s", (first,)
        ).fetchone()[0]
        == 0
    )
    assert source_of(owner, second) == shared
    seen = viewer_sees(api, second)
    assert seen["poster_url"].endswith(f"/i/{poster}")
    assert seen["backdrop_url"].endswith(f"/i/{backdrop}")
    assert seen["source_title"] == "Kattalan 1"


@needs_database
def test_a_shared_age_rating_changes_for_all_or_for_a_separate_copy(api, admin, owner):
    first, _, _ = donor(owner, "Kattalan 1", vj_id=vj(owner, "VJ Junior"))
    second = title(owner, "Kattalan 2", vj_id=vj(owner, "VJ Emmy"))
    reuse(api, admin, second, first, replace=True)
    headers = as_user(admin)

    api.patch(f"{ADMIN}/editions/{second}", json={"age_rating": "13"}, headers=headers)
    assert edition(api, admin, first)["age_rating"] == "13"

    before = sources(owner)
    response = api.patch(
        f"{ADMIN}/editions/{second}",
        json={"age_rating": "18", "separate_details": True},
        headers=headers,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["age_rating"] == "18"
    assert body["shared_with"] == 0
    assert body["details_from"] == "manual"
    assert body["source_title"] == "Kattalan 1"
    assert body["poster_path"] == edition(api, admin, first)["poster_path"]
    assert sources(owner) == before + 1
    assert edition(api, admin, first)["age_rating"] == "13"
    assert edition(api, admin, first)["shared_with"] == 0

    # Its own already: no further copy.
    api.patch(
        f"{ADMIN}/editions/{second}",
        json={"age_rating": "16", "separate_details": True},
        headers=headers,
    )
    assert sources(owner) == before + 1


@needs_database
def test_a_title_without_details_has_none_to_separate(api, admin, owner):
    made = draft(api, admin)

    response = api.patch(
        f"{ADMIN}/editions/{made['edition_id']}",
        json={"separate_details": True},
        headers=as_user(admin),
    )

    assert response.status_code == 400
