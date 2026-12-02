"""Typed-in details in full, and the age rating an admin sets (0027).

The database tests need a local test Postgres: see tests/db_support.py.
"""

# The owner, admin, api and tmdb fixtures come from test_admin; ruff reads
# each use of them as a parameter as redefining the import.
# ruff: noqa: F811

from datetime import date

import pytest

from app import catalogue
from app.admin_catalogue import AGE_RATINGS, AdminError, clean_age_rating
from app.tmdb import MovieDetails
from tests.db_support import needs_database
from tests.test_admin import (  # noqa: F401
    admin,
    api,
    draft,
    edition,
    new_tmdb_id,
    owner,
    tmdb,
)
from tests.test_admin_library import viewer_sees
from tests.test_database import as_user
from tests.test_discovery import title
from tests.test_viewer import vj

ADMIN = "/api/v1/admin/editions"


# --- Without a database -----------------------------------------------------------


@pytest.mark.parametrize("rating", AGE_RATINGS)
def test_each_age_rating_is_accepted(rating):
    assert clean_age_rating(rating) == rating
    assert clean_age_rating(f" {rating} ") == rating


@pytest.mark.parametrize("empty", [None, "", "  "])
def test_an_empty_age_rating_clears_it(empty):
    assert clean_age_rating(empty) is None


@pytest.mark.parametrize("bad", ["PG-13", "12", "18+", "ALL", "0"])
def test_other_age_ratings_are_refused(bad):
    with pytest.raises(AdminError):
        clean_age_rating(bad)


# --- Typed-in details ---------------------------------------------------------------


@needs_database
def test_typed_details_take_an_age_rating_a_trailer_and_a_backdrop(api, admin, owner):
    made = draft(api, admin, title="Kampala Nights")
    edition_id = made["edition_id"]
    backdrop = f"posters/{edition_id}/{'b' * 22}.jpg"

    response = api.put(
        f"{ADMIN}/{edition_id}/source",
        json={
            "manual": {
                "title": "Kampala Nights",
                "overview": "A local film.",
                "year": 2024,
                "genres": ["Drama"],
                "age_rating": "16",
                "trailer": "https://youtu.be/abc123XYZ",
                "backdrop_path": backdrop,
            }
        },
        headers=as_user(admin),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["details_from"] == "manual"
    assert body["age_rating"] == "16"
    assert body["trailer_key"] == "abc123XYZ"
    assert body["backdrop_url"].endswith(f"/i/{backdrop}")
    # Nothing new is needed to publish: the same checks as before.
    assert body["missing"] == [
        "a ready video",
        "a chosen poster",
        "a confirmed VJ credit",
    ]


@needs_database
def test_typed_details_without_the_new_fields_work_as_before(api, admin, owner):
    made = draft(api, admin, title="Kabaka")

    response = api.put(
        f"{ADMIN}/{made['edition_id']}/source",
        json={"manual": {"title": "Kabaka"}},
        headers=as_user(admin),
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["age_rating"] is None
    assert body["trailer_key"] is None
    assert body["backdrop_url"] is None


@needs_database
@pytest.mark.parametrize(
    ("extra", "status"),
    [
        ({"age_rating": "PG"}, 400),
        ({"trailer": "https://vimeo.com/1"}, 400),
        ({"backdrop_path": "/tmdb.jpg"}, 400),
        ({"age_rating": "1234"}, 422),
    ],
)
def test_a_bad_extra_refuses_the_typed_details_whole(api, admin, owner, extra, status):
    made = draft(api, admin, title="Kabaka")
    edition_id = made["edition_id"]

    response = api.put(
        f"{ADMIN}/{edition_id}/source",
        json={"manual": {"title": "Kabaka", **extra}},
        headers=as_user(admin),
    )

    assert response.status_code == status, response.text
    assert edition(api, admin, edition_id)["details_from"] is None
    assert (
        owner.execute(
            "select count(*) from public.sources where title = 'Kabaka'"
        ).fetchone()[0]
        == 0
    )


@needs_database
def test_another_titles_backdrop_is_refused_in_typed_details(api, admin, owner):
    first = draft(api, admin, title="First")
    second = draft(api, admin, title="Second")

    response = api.put(
        f"{ADMIN}/{second['edition_id']}/source",
        json={
            "manual": {
                "title": "Second",
                "backdrop_path": f"posters/{first['edition_id']}/{'c' * 22}.jpg",
            }
        },
        headers=as_user(admin),
    )

    assert response.status_code == 400, response.text


# --- Setting and clearing it ------------------------------------------------------


@needs_database
def test_an_age_rating_is_set_and_cleared_on_any_title(api, admin, owner):
    fast = title(owner, "Fast X", vj_id=vj(owner, "VJ Junior"))

    response = api.patch(
        f"{ADMIN}/{fast}", json={"age_rating": "13"}, headers=as_user(admin)
    )

    assert response.status_code == 200, response.text
    assert response.json()["age_rating"] == "13"
    assert viewer_sees(api, fast)["age_rating"] == "13"

    # Other fields sent with it are changed too; empty clears it.
    response = api.patch(
        f"{ADMIN}/{fast}",
        json={"age_rating": "", "overview": "In Luganda."},
        headers=as_user(admin),
    )
    assert response.status_code == 200, response.text
    assert response.json()["age_rating"] is None
    seen = viewer_sees(api, fast)
    assert seen["age_rating"] is None
    assert seen["overview"] == "In Luganda."


@needs_database
def test_a_bad_age_rating_changes_nothing(api, admin, owner):
    fast = title(owner, "Fast X", vj_id=vj(owner, "VJ Junior"))

    response = api.patch(
        f"{ADMIN}/{fast}",
        json={"age_rating": "PG", "overview": "Changed?"},
        headers=as_user(admin),
    )

    assert response.status_code == 400, response.text
    assert edition(api, admin, fast)["overview"] is None


@needs_database
def test_a_title_without_details_has_no_age_rating_to_set(api, admin, owner):
    made = draft(api, admin)

    response = api.patch(
        f"{ADMIN}/{made['edition_id']}",
        json={"age_rating": "18"},
        headers=as_user(admin),
    )

    assert response.status_code == 400, response.text
    assert "details first" in response.json()["detail"]


@needs_database
def test_every_vjs_edition_of_a_title_shares_its_age_rating(api, admin, owner, tmdb):
    tmdb_id = new_tmdb_id()
    tmdb.add_movie(tmdb_id, "Shared", 2023)
    first = draft(api, admin, title="Shared")["edition_id"]
    second = draft(api, admin, title="Shared")["edition_id"]
    for edition_id in (first, second):
        response = api.put(
            f"{ADMIN}/{edition_id}/source",
            json={"tmdb_id": tmdb_id},
            headers=as_user(admin),
        )
        assert response.status_code == 200, response.text

    api.patch(f"{ADMIN}/{first}", json={"age_rating": "7"}, headers=as_user(admin))

    assert edition(api, admin, second)["age_rating"] == "7"


# --- TMDB never touches it ----------------------------------------------------------


@needs_database
def test_tmdbs_refresh_keeps_the_age_rating(api, admin, owner, tmdb):
    tmdb_id = new_tmdb_id()
    tmdb.add_movie(tmdb_id, "Refreshed", 2023)
    edition_id = draft(api, admin, title="Refreshed")["edition_id"]
    source = f"{ADMIN}/{edition_id}/source"
    assert (
        api.put(source, json={"tmdb_id": tmdb_id}, headers=as_user(admin)).status_code
        == 200
    )
    api.patch(
        f"{ADMIN}/{edition_id}", json={"age_rating": "18"}, headers=as_user(admin)
    )

    # Chosen again from TMDB, and refreshed as the background refresh does.
    assert (
        api.put(source, json={"tmdb_id": tmdb_id}, headers=as_user(admin)).status_code
        == 200
    )
    changed = catalogue.save_details(
        owner,
        MovieDetails(
            tmdb_id=tmdb_id,
            title="Refreshed again",
            original_title=None,
            overview=None,
            release_date=date(2023, 5, 1),
            runtime_minutes=None,
            genres=(),
            poster_path=None,
            backdrop_path=None,
        ),
    )

    assert changed == 1
    body = edition(api, admin, edition_id)
    assert body["source_title"] == "Refreshed again"
    assert body["age_rating"] == "18"
