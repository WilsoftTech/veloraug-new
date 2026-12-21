# ruff: noqa: F811 (the fixtures imported from test_media_publisher)
"""Milestone 2: a publish is verified in R2 before the original is ready and
its local files go. Local playlists are checked first; then the listing,
sizes, MD5 ETags of objects sent in one request, and read-back ranges of
objects sent in parts. The bucket is faked; see FakeBucket. The real R2 is
checked by scripts/check_r2.py.
"""

import os
from pathlib import Path

import psycopg
import pytest

from app.media_publisher import (
    Publisher,
    PublishError,
    Quality,
    Sent,
    digests,
    hls_problems,
    sample_offsets,
    verify_remote,
)
from app.media_worker import Worker
from tests.db_support import needs_database
from tests.test_media_publisher import (  # noqa: F401 (fixtures)
    FakeBucket,
    converted,
    folders,
    media_database,
    movie,
    playlist,
    qualities_of,
    quiet_queue,
    state_of,
    waiting_original,
)

QUALITIES = [Quality("360p", 640, 360, 1), Quality("720p", 1280, 720, 2)]


def made(tmp_path) -> Path:
    """Converted files for one original, as FFmpeg leaves them."""
    original = "11111111-1111-4111-8111-111111111111"
    (tmp_path / "uploads").mkdir(exist_ok=True)
    converted(tmp_path, tmp_path / "uploads", original)
    return tmp_path / original


def sent_to(bucket: FakeBucket, out: Path, prefix: str = "p") -> dict[str, Sent]:
    sent = {}
    for path in sorted(p for p in out.rglob("*") if p.is_file()):
        key = f"{prefix}/{path.relative_to(out).as_posix()}"
        md5, sha = digests(path)
        bucket.upload(path, key, "x", sha256=sha)
        sent[key] = Sent(path, path.stat().st_size, md5, sha)
    return sent


# --- Local playlists, before anything is sent --------------------------------


def test_whole_converted_files_have_no_problems(tmp_path):
    assert hls_problems(made(tmp_path), QUALITIES) == []


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (lambda out: (out / "360p" / "seg_00001.m4s").unlink(), "missing seg_00001"),
        (
            lambda out: (out / "720p" / "index.m3u8").write_text(
                playlist(1).replace("#EXT-X-ENDLIST\n", "")
            ),
            "isn't finished",
        ),
        (
            lambda out: (out / "360p" / "index.m3u8").write_text(
                playlist(0).replace("seg_00002.m4s", "../../../etc/passwd")
            ),
            "names '../../../etc/passwd'",
        ),
        (
            lambda out: (out / "360p" / "index.m3u8").write_text(
                playlist(0).replace("seg_00002.m4s", "https://evil.example/x.m4s")
            ),
            "names 'https://evil.example/x.m4s'",
        ),
        (
            lambda out: (out / "360p" / "index.m3u8").write_text(playlist(0, 0)),
            "names no chunks",
        ),
        (lambda out: (out / "720p" / "index.m3u8").unlink(), "720p has no playlist"),
    ],
)
def test_broken_converted_files_are_never_published(tmp_path, change, problem):
    out = made(tmp_path)
    change(out)

    problems = hls_problems(out, QUALITIES)

    assert any(problem in p for p in problems), problems


def test_a_master_naming_no_quality_is_a_problem(tmp_path):
    assert hls_problems(made(tmp_path), []) == ["The master playlist names no quality."]


def test_read_back_ranges_cover_the_start_the_end_and_between():
    assert sample_offsets(0) == []
    assert sample_offsets(500, width=1000) == [(0, 500)]
    offsets = sample_offsets(10_000, samples=4, width=1000)
    assert offsets[0] == (0, 1000)
    assert offsets[-1] == (9000, 1000)
    assert len(offsets) == 4


# --- The R2 check --------------------------------------------------------------


def test_an_intact_publish_is_checked_by_md5(tmp_path):
    bucket = FakeBucket()
    sent = sent_to(bucket, made(tmp_path))

    check = verify_remote(bucket, "p", sent)

    assert check.problems == []
    assert check.md5_checked == len(sent)
    assert check.ranges_checked == check.size_only == 0
    # Every object carries its SHA-256 for later audits.
    assert all(bucket.metadata[k]["sha256"] == s.sha256 for k, s in sent.items())


def test_a_same_size_corrupt_copy_is_caught_by_its_md5(tmp_path):
    # A size check alone, as before Milestone 2, passed this.
    bucket = FakeBucket(corrupt="720p/seg_00001.m4s")
    sent = sent_to(bucket, made(tmp_path))

    check = verify_remote(bucket, "p", sent)

    assert check.problems == ["R2's copy of 720p/seg_00001.m4s differs."]


def test_a_missing_or_short_object_is_caught(tmp_path):
    out = made(tmp_path)
    dropped = FakeBucket(drop="360p/index.m3u8")
    assert verify_remote(dropped, "p", sent_to(dropped, out)).problems == [
        "R2 has no 360p/index.m3u8."
    ]
    short = FakeBucket(wrong_size_for="360p/init_0.mp4")
    [problem] = verify_remote(short, "p", sent_to(short, out)).problems
    assert problem == "R2 has 699 bytes for 360p/init_0.mp4 instead of 700."


def test_an_object_sent_in_parts_is_read_back_not_trusted_by_etag(tmp_path):
    # A multipart ETag isn't a checksum of the content, so it is never used.
    out = made(tmp_path)
    intact = FakeBucket(multipart_threshold=3000)
    check = verify_remote(intact, "p", sent_to(intact, out))
    assert check.problems == []
    assert check.ranges_checked >= 2  # both download.mp4 files, 4000 bytes
    assert intact.ranges_read == check.ranges_checked

    corrupt = FakeBucket(multipart_threshold=3000, corrupt="720p/download.mp4")
    check = verify_remote(corrupt, "p", sent_to(corrupt, out))
    assert check.problems == ["R2's copy of 720p/download.mp4 differs."]


def test_an_etag_that_isnt_an_md5_falls_back_to_the_size(tmp_path):
    bucket = FakeBucket(odd_etags=True)
    sent = sent_to(bucket, made(tmp_path))

    check = verify_remote(bucket, "p", sent)

    assert check.problems == []
    assert check.size_only == len(sent)


def test_objects_left_by_an_earlier_attempt_are_counted_not_failed(tmp_path):
    bucket = FakeBucket()
    sent = sent_to(bucket, made(tmp_path))
    bucket.put("p/360p/seg_00099.m4s", b"old")

    check = verify_remote(bucket, "p", sent)

    assert (check.problems, check.unexpected) == ([], 1)


# --- Publishing, on a real Postgres --------------------------------------------


@needs_database
def test_a_corrupt_upload_keeps_the_original_publishing_with_its_files(
    owner_url, media_database, folders, movie, quiet_queue
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    bucket = FakeBucket(corrupt="360p/seg_00002.m4s")

    with pytest.raises(PublishError) as failure:
        Publisher(media_database, bucket, uploads, output).publish(original_id)

    assert "360p/seg_00002.m4s differs" in str(failure.value)
    assert state_of(owner_url, original_id)[0] == "publishing"
    assert qualities_of(owner_url, original_id) == []
    assert (output / str(original_id) / "master.m3u8").exists()
    assert (uploads / str(original_id)).exists()


@needs_database
def test_unfinished_playlists_are_refused_before_anything_is_sent(
    owner_url, media_database, folders, movie, quiet_queue
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    index = output / str(original_id) / "720p" / "index.m3u8"
    index.write_text(playlist(1).replace("#EXT-X-ENDLIST\n", ""))
    bucket = FakeBucket()

    with pytest.raises(PublishError):
        Publisher(media_database, bucket, uploads, output).publish(original_id)

    assert bucket.order == []
    assert state_of(owner_url, original_id)[0] == "publishing"


@needs_database
def test_a_failed_verification_is_retried_with_its_own_code(
    owner_url, media_database, folders, movie, quiet_queue
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    bucket = FakeBucket(drop="master.m3u8")
    worker = Worker(
        media_database,
        uploads,
        output,
        publisher=Publisher(media_database, bucket, uploads, output),
    )

    assert worker.run_once() is True

    with psycopg.connect(owner_url) as conn:
        state, attempts, code, waiting = conn.execute(
            """
            select state, attempts, failure_code, next_attempt_at > now()
            from public.media_originals where id = %s
            """,
            (original_id,),
        ).fetchone()
    assert (state, attempts, code, waiting) == (
        "publishing",
        1,
        "verification_failed",
        True,
    )
    assert (output / str(original_id)).exists()


@needs_database
def test_a_symbolic_link_in_the_output_is_never_uploaded(
    owner_url, media_database, folders, movie, quiet_queue, tmp_path
):
    uploads, output = folders
    original_id = waiting_original(owner_url, movie)
    converted(output, uploads, original_id)
    secret = tmp_path / "secret.env"
    secret.write_text("VELORAUG_R2_SECRET_ACCESS_KEY=not-for-r2")
    try:
        (output / str(original_id) / "360p" / "extra.m4s").symlink_to(secret)
    except OSError:
        pytest.skip("this system can't make symbolic links")
    bucket = FakeBucket()

    with pytest.raises(PublishError):
        Publisher(media_database, bucket, uploads, output).publish(original_id)

    assert bucket.order == []
    assert os.path.exists(secret)
