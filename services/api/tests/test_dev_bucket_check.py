"""The development bucket check's verdicts, without a database or R2."""

from scripts.dev_bucket_check import Facts, Film, classify

ITEM = "11111111-1111-1111-1111-111111111111"
EDITION = "22222222-2222-2222-2222-222222222222"
COPIED = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
WAITING = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
TEST = "cccccccc-cccc-cccc-cccc-cccccccccccc"
NOBODY = "dddddddd-dddd-dddd-dddd-dddddddddddd"


def film(title, *, test=False, status="published"):
    return Film(ITEM, EDITION, title, None, None, test, status)


def facts(**extra):
    found = Facts(
        dev_films={
            COPIED: film("Copied"),
            WAITING: film("Waiting"),
            TEST: film("Test", test=True),
        },
        prod_ready={COPIED},
    )
    for name, value in extra.items():
        setattr(found, name, value)
    return found


def folder(original):
    return f"movies/{ITEM}/{original}/"


def lister(prod):
    return lambda prefix: {k: s for k, s in prod.items() if k.startswith(prefix)}


def verdicts(groups):
    return {k: g.verdict for g in groups for k in g.keys}


def test_a_film_whole_in_production_is_safe():
    dev = {folder(COPIED) + "master.m3u8": 10, folder(COPIED) + "720p/seg_1.m4s": 99}
    groups = classify(dev, lister(dict(dev)), facts())
    assert set(verdicts(groups).values()) == {"safe"}
    assert groups[0].bytes == 109 and groups[0].label == "Copied"


def test_a_film_with_one_file_missing_or_different_is_kept_whole():
    dev = {folder(COPIED) + "master.m3u8": 10, folder(COPIED) + "720p/seg_1.m4s": 99}
    prod = {folder(COPIED) + "master.m3u8": 10, folder(COPIED) + "720p/seg_1.m4s": 98}
    assert set(verdicts(classify(dev, lister(prod), facts())).values()) == {"keep"}
    del prod[folder(COPIED) + "720p/seg_1.m4s"]
    assert set(verdicts(classify(dev, lister(prod), facts())).values()) == {"keep"}


def test_files_in_production_are_kept_if_production_hasnt_the_original_ready():
    """Files copied by a run that stopped before the rows."""
    dev = {folder(WAITING) + "master.m3u8": 10}
    groups = classify(dev, lister(dict(dev)), facts())
    assert verdicts(groups) == {folder(WAITING) + "master.m3u8": "keep"}
    assert "only copy" in groups[0].reason


def test_test_editions_and_unnamed_files_are_listed_apart():
    dev = {
        folder(TEST) + "master.m3u8": 1,
        folder(NOBODY) + "master.m3u8": 1,
        "stray.txt": 1,
    }
    found = verdicts(classify(dev, lister({}), facts()))
    assert found == {
        folder(TEST) + "master.m3u8": "test",
        folder(NOBODY) + "master.m3u8": "unknown",
        "stray.txt": "unknown",
    }


def test_an_original_is_removable_only_once_its_film_is_ready_on_production():
    dev = {
        f"originals/{COPIED}": 5,
        f"originals/{WAITING}": 5,
        f"originals/{NOBODY}": 5,
    }
    found = verdicts(classify(dev, lister({}), facts()))
    assert found == {
        f"originals/{COPIED}": "original",
        f"originals/{WAITING}": "keep",
        f"originals/{NOBODY}": "unknown",
    }


def test_an_image_is_safe_only_if_identical_in_production_and_not_held():
    dev = {
        "posters/e/a.jpg": 7,
        "posters/e/b.jpg": 7,
        "vjs/v/c.jpg": 7,
        "vjs/v/d.jpg": 7,
    }
    prod = {"posters/e/a.jpg": 7, "posters/e/b.jpg": 7, "vjs/v/c.jpg": 6}
    found = verdicts(
        classify(dev, lister(prod), facts(held_images={"posters/e/b.jpg"}))
    )
    assert found == {
        "posters/e/a.jpg": "safe",
        "posters/e/b.jpg": "keep",
        "vjs/v/c.jpg": "keep",
        "vjs/v/d.jpg": "keep",
    }
