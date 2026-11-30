# ruff: noqa: F811 (the fixtures imported from test_media_publisher)
"""The database-to-R2 comparison, app.media_reconcile. Read-only."""

import os
import uuid

import psycopg

from app.media_publisher import Publisher
from app.media_reconcile import (
    Original,
    compare,
    render,
    run,
    settle,
)
from app.media_worker import Worker
from tests.db_support import needs_database
from tests.test_media_publisher import (  # noqa: F401 (fixtures)
    MASTER,
    FakeBucket,
    converted,
    folders,
    media_database,
    movie,
    playlist,
    quiet_queue,
    waiting_original,
)

ITEM = uuid.uuid4()


def whole_film(bucket: FakeBucket, item=ITEM, original=None):
    """A published film as the worker leaves it in R2. Answers its id and
    its renditions as the database records them."""
    original = original or uuid.uuid4()
    prefix = f"movies/{item}/{original}"
    heights = {}
    for index, name in enumerate(("360p", "720p")):
        files = {
            f"init_{index}.mp4": os.urandom(700),
            **{f"seg_{n:05d}.m4s": os.urandom(1000 + n) for n in range(3)},
            "index.m3u8": playlist(index).encode(),
        }
        for path, data in files.items():
            bucket.put(f"{prefix}/{name}/{path}", data)
        bucket.put(f"{prefix}/{name}/download.mp4", os.urandom(4000))
        heights[int(name[:-1])] = sum(len(d) for d in files.values())
    bucket.put(f"{prefix}/master.m3u8", MASTER.encode())
    return original, heights


def check(bucket, originals, renditions):
    def read(key):
        return bucket.objects[key][0].decode()

    return compare(originals, renditions, bucket.list(""), read)


def categories(report):
    return sorted((f.category, f.detail) for f in report.findings)


def ready(original, item=ITEM, state="ready"):
    return {original: Original(original, item, state)}


# --- Needs no database -------------------------------------------------------


def test_a_whole_published_film_has_no_findings():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)

    report = check(bucket, ready(original), {original: heights})

    assert report.findings == []
    assert report.ready_films == 1
    assert report.objects == len(bucket.objects)
    assert report.ready_bytes == report.bytes
    assert not report.broken
    assert "Every published film is whole" in render(report, 0, entries=False)


def test_a_missing_or_empty_chunk_breaks_the_film():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    prefix = f"movies/{ITEM}/{original}"
    del bucket.objects[f"{prefix}/360p/seg_00001.m4s"]
    bucket.put(f"{prefix}/720p/seg_00002.m4s", b"")

    report = check(bucket, ready(original), {original: heights})

    broken = [f.detail for f in report.findings if f.category == "ready_broken"]
    assert broken == [
        "360p: 1 of 4 files missing or empty, first seg_00001.m4s",
        "720p: 1 of 4 files missing or empty, first seg_00002.m4s",
    ]
    assert report.broken


def test_no_master_playlist_breaks_the_film():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    del bucket.objects[f"movies/{ITEM}/{original}/master.m3u8"]

    report = check(bucket, ready(original), {original: heights})

    assert ("ready_broken", "no master playlist") in categories(report)


def test_a_missing_or_unfinished_quality_playlist_breaks_the_film():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    prefix = f"movies/{ITEM}/{original}"
    del bucket.objects[f"{prefix}/360p/index.m3u8"]
    unfinished = playlist(1).replace("#EXT-X-ENDLIST\n", "").encode()
    bucket.put(f"{prefix}/720p/index.m3u8", unfinished)
    heights[720] = heights[720] - len(playlist(1)) + len(unfinished)

    found = categories(check(bucket, ready(original), {original: heights}))

    assert found == [
        ("ready_broken", "360p: no playlist"),
        ("ready_broken", "720p: playlist not finished"),
    ]


def test_an_unreadable_playlist_is_a_finding_not_a_crash():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)

    def read(key):
        if key.endswith("720p/index.m3u8"):
            raise ConnectionError("R2 hung up")
        return bucket.objects[key][0].decode()

    report = compare(ready(original), {original: heights}, bucket.list(""), read)

    assert categories(report) == [
        ("ready_broken", "720p: playlist unreadable: ConnectionError")
    ]


def test_a_missing_download_file_is_a_warning():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    del bucket.objects[f"movies/{ITEM}/{original}/720p/download.mp4"]

    report = check(bucket, ready(original), {original: heights})

    assert categories(report) == [("ready_no_download", "720p")]
    assert not report.broken


def test_a_film_with_several_findings_counts_its_bytes_once():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    for name in ("360p", "720p"):
        del bucket.objects[f"movies/{ITEM}/{original}/{name}/download.mp4"]

    report = check(bucket, ready(original), {original: heights})

    assert report.by_category()["ready_no_download"] == (
        2,
        len(bucket.objects),
        report.bytes,
    )


def test_bytes_that_differ_from_the_database_are_a_warning():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    heights[360] += 1

    report = check(bucket, ready(original), {original: heights})

    assert categories(report) == [
        (
            "ready_bytes_differ",
            f"360p: {heights[360] - 1} bytes in R2, {heights[360]} recorded",
        )
    ]
    assert not report.broken


def test_files_no_playlist_names_are_counted():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    bucket.put(f"movies/{ITEM}/{original}/360p/seg_09999.m4s", b"old")
    heights[360] += 3

    report = check(bucket, ready(original), {original: heights})

    assert categories(report) == [("ready_extra", "1 files, first 360p/seg_09999.m4s")]


def test_qualities_that_differ_from_the_database_break_the_film():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    heights[1080] = 5

    report = check(bucket, ready(original), {original: heights})

    assert (
        "ready_broken",
        "qualities differ: playlist [360, 720], database [360, 720, 1080]",
    ) in categories(report)


def test_a_published_film_with_nothing_in_r2_is_missing():
    original = uuid.uuid4()

    report = check(FakeBucket(), ready(original), {})

    assert categories(report) == [("ready_missing", "no files under its folder")]
    assert report.broken


def test_folders_without_their_original_are_unknown():
    bucket = FakeBucket()
    stray, _ = whole_film(bucket)
    moved, heights = whole_film(bucket, item=uuid.uuid4())

    report = check(bucket, ready(moved), {moved: heights})

    found = {f.original_id: f for f in report.findings if f.category == "unknown"}
    assert found[str(stray)].detail == "no such original"
    assert found[str(stray)].objects == 13
    assert found[str(moved)].detail == f"the original belongs to item {ITEM}"
    # It is published, but not where the database looks for it.
    assert ("ready_missing", "no files under its folder") in categories(report)


def test_files_of_originals_that_arent_ready_are_leftovers():
    bucket = FakeBucket()
    originals = {}
    for state in ("publishing", "failed", "removing", "removed", "refused"):
        original, _ = whole_film(bucket)
        originals[original] = Original(original, ITEM, state)

    report = check(bucket, originals, {})

    notes = {f.state: f.detail for f in report.findings}
    assert {f.category for f in report.findings} == {"not_ready"}
    assert notes["removed"] == "left after removal"
    assert notes["publishing"] == "a publish in progress or being retried"
    assert not report.broken
    assert report.ready_films == 0


def test_legacy_originals_and_other_files_are_accounted_for():
    bucket = FakeBucket()
    kept = uuid.uuid4()
    bucket.put(f"originals/{kept}", b"x" * 50)
    bucket.put("checks/probe", b"yy")
    bucket.put("stray.txt", b"z")

    report = check(bucket, ready(kept), {})

    legacy = [f for f in report.findings if f.category == "legacy_original"]
    assert [(f.original_id, f.state, f.bytes) for f in legacy] == [
        (str(kept), "ready", 50)
    ]
    other = sorted(
        (f.detail, f.objects) for f in report.findings if f.category == "other"
    )
    assert other == [("checks/", 1), ("stray.txt", 1)]


def test_findings_about_originals_that_changed_meanwhile_are_left_out():
    bucket = FakeBucket()
    gone, _ = whole_film(bucket)
    held, _ = whole_film(bucket)
    del bucket.objects[f"movies/{ITEM}/{gone}/master.m3u8"]
    del bucket.objects[f"movies/{ITEM}/{held}/master.m3u8"]
    originals = {**ready(gone), **ready(held)}
    report = check(bucket, originals, {})

    dropped = settle(report, originals, {gone: "removing", held: "ready"})

    assert dropped == 1
    assert [f.original_id for f in report.findings] == [str(held)]


def test_the_summary_groups_by_severity_and_never_shows_keys():
    bucket = FakeBucket()
    original, heights = whole_film(bucket)
    del bucket.objects[f"movies/{ITEM}/{original}/720p/download.mp4"]
    bucket.put("checks/probe", b"yy")

    report = check(bucket, ready(original) | ready(uuid.uuid4()), {original: heights})
    text = render(report, 2, entries=True)

    assert "Problems: playback is affected:" in text
    assert "ready_missing" in text
    assert "Warnings:" in text
    assert "2 finding(s) left out" in text
    assert f"movies/{ITEM}/{original}/" not in text


# --- Against the database ----------------------------------------------------


@needs_database
def test_a_film_the_worker_published_compares_whole(
    owner_url, media_database, folders, movie, quiet_queue
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    bucket = FakeBucket()
    publisher = Publisher(media_database, bucket, uploads, output)
    assert Worker(media_database, uploads, output, publisher=publisher).run_once()
    before = dict(bucket.objects)

    report, dropped = run(media_database, bucket, movie)

    assert report.findings == []
    assert dropped == 0
    assert report.ready_films == 1
    # It only reads.
    assert bucket.objects == before

    del bucket.objects[f"movies/{movie}/{original_id}/360p/seg_00000.m4s"]
    report, _ = run(media_database, bucket, movie)
    assert [f.category for f in report.findings] == ["ready_broken"]
    assert report.broken


@needs_database
def test_a_film_removed_during_the_run_isnt_reported(
    owner_url, media_database, folders, movie, quiet_queue
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    bucket = FakeBucket()
    publisher = Publisher(media_database, bucket, uploads, output)
    assert Worker(media_database, uploads, output, publisher=publisher).run_once()
    listing = bucket.list

    def list_while_removing(prefix):
        # An admin deletes the film just as the bucket is listed.
        with psycopg.connect(owner_url) as conn:
            conn.execute(
                "update public.media_originals set state = 'removing' where id = %s",
                (original_id,),
            )
        bucket.delete_prefix(f"movies/{movie}/{original_id}/")
        return listing(prefix)

    bucket.list = list_while_removing

    report, dropped = run(media_database, bucket, movie)

    assert report.findings == []
    assert dropped == 1
