"""Publishing converted originals to private Cloudflare R2, and removing them.

The media worker calls this once an original is converted and 'publishing'.
Every chunk is uploaded first, then each quality's playlist, then the master
playlist, so no playlist ever names a file that isn't there yet. Chunks and
playlists go up UPLOAD_WORKERS at a time; large files, which go up in parts
already, one at a time; the master playlist last, alone. Only once
publication is verified is the original marked 'ready', and only then are
the local copies deleted. See "R2" in docs/step-07a-uploads-plan.md.

Verification, since Milestone 2 (docs/architecture/MEDIA_LIFECYCLE.md):
1. Before anything is sent, the local playlists must be whole: the master
   names each quality, and each quality's playlist is finished
   (#EXT-X-ENDLIST), names at least one chunk, and names only plain files in
   its own folder that exist.
2. Each object goes up with its SHA-256 in its metadata (x-amz-meta-sha256),
   a record for later audits and recovery checks.
3. Afterwards the R2 listing of the original's folder must hold every object
   sent, at its size. An object sent in one request must also have, as its
   ETag, the MD5 R2 itself computed of what it stored. An object sent in
   parts has no such ETag (a multipart ETag isn't a checksum of the
   content), so byte ranges at its start, end and evenly between are read
   back and compared with the local file.
An ETag that isn't an MD5, as some S3 services give, is logged and the size
alone is trusted for that object, so a provider difference can't stop every
publish. A mismatch always stops it.

Until 19 November 2026 the original itself also went to R2, in Infrequent
Access, under originals/. It no longer does: the owner keeps their own copy,
which saves about a third of each film's storage. Removing an original still
deletes anything left under originals/.

Paths in R2 use VeloraUG's IDs only:

    movies/<item id>/<original id>/master.m3u8
    movies/<item id>/<original id>/<quality>/index.m3u8, init_N.mp4, seg_*.m4s,
        and download.mp4, the whole video as one file, since Step 12A
    originals/<original id>   (published before 19 November 2026 only)
"""

import errno
import hashlib
import logging
import re
import shutil
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.db import Database
from app.playback import DOWNLOAD_FILE

logger = logging.getLogger("veloraug.media_worker")

CONTENT_TYPES = {
    ".m3u8": "application/vnd.apple.mpegurl",
    ".m4s": "video/iso.segment",
    ".mp4": "video/mp4",
}
# Every path includes the original's ID, so a published file never changes.
IMMUTABLE = "max-age=31536000, immutable"
# Chunks sent to R2 at once. One at a time, a film's 900-1,400 objects took a
# median 7.4 minutes in production (50 films, 28-30 Nov 2026), about 0.38 s
# each: mostly waiting for each answer, not bandwidth. 1 sends one at a time,
# as before. VELORAUG_MEDIA_UPLOAD_WORKERS sets it.
UPLOAD_WORKERS = 8
# The client's connections: room for the most upload workers allowed, or for
# one large file's parts while the checks read ranges.
MAX_CONNECTIONS = 32


class PublishError(Exception):
    """Publishing can't finish. The message is shown to the owner."""


_ID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
# The only folders anything here deletes from R2: one original's published
# files, a file left under originals/ from before 19 November 2026, and
# check_r2.py's own test folder. Each is named by IDs alone.
_DELETABLE = re.compile(rf"movies/{_ID}/{_ID}/|originals/{_ID}|checks/{_ID}/")


def deletable(prefix: str) -> str:
    """The prefix, if deleting everything under it can only reach one
    original's or one check's objects. Anything else raises, so a bug that
    builds an empty, shortened or unexpected prefix can never empty the
    bucket or another film's folder."""
    if not isinstance(prefix, str) or not _DELETABLE.fullmatch(prefix):
        raise ValueError("Refusing to delete from R2 outside one original's folder.")
    return prefix


def remove_tree(path: Path, *, strict: bool = False) -> bool:
    """Deletes one original's output folder. True when it is gone.

    Never follows or deletes through a symbolic link: a link where the folder
    should be is left, and logged. Every file that can't be deleted is logged,
    instead of being ignored silently as before. With `strict`, a failure
    raises, so the caller's state change doesn't happen."""
    if path.is_symlink():
        logger.error("not deleting %s: it is a symbolic link", path.name)
        if strict:
            raise OSError(errno.ELOOP, "refusing to delete a symbolic link")
        return False
    if not path.exists():
        return True
    problems: list[str] = []

    def note(function, failed, error):
        problems.append(type(error).__name__)
        logger.warning("could not delete %s: %s", Path(failed).name, error)

    shutil.rmtree(path, onexc=note)
    gone = not path.exists()
    if strict and not gone:
        raise OSError(errno.EBUSY, f"{len(problems)} file(s) couldn't be deleted")
    return gone


class Store(Protocol):
    # Files this size or larger are sent in parts.
    multipart_threshold: int

    def upload(
        self,
        path: Path,
        key: str,
        content_type: str,
        cache_control: str | None = None,
        infrequent: bool = False,
        sha256: str | None = None,
    ) -> None: ...

    def size(self, key: str) -> int | None: ...

    def list(self, prefix: str) -> dict[str, tuple[int, str | None]]:
        """Every object under prefix: key -> (size, ETag without quotes)."""
        ...

    def read_range(self, key: str, start: int, length: int) -> bytes: ...

    def delete_prefix(self, prefix: str) -> int: ...

    def download(self, key: str, path: Path) -> None: ...

    def read_url(self, key: str) -> str: ...


class R2Settings(BaseSettings):
    """VELORAUG_R2_* variables, from services/api/.env.r2, which only the
    worker's container gets. All four, or none: without them the worker
    converts, and originals wait in 'publishing'."""

    model_config = SettingsConfigDict(
        env_prefix="VELORAUG_R2_", env_ignore_empty=True, hide_input_in_errors=True
    )

    endpoint: str | None = None
    bucket: str | None = None
    access_key_id: SecretStr | None = None
    secret_access_key: SecretStr | None = None

    @field_validator("endpoint")
    @classmethod
    def require_r2_endpoint(cls, url: str | None) -> str | None:
        if url is None:
            return None
        parts = urlsplit(url)
        host = parts.hostname or ""
        if parts.scheme != "https" or not host.endswith(".r2.cloudflarestorage.com"):
            raise ValueError(
                "endpoint must be https://<account ID>.r2.cloudflarestorage.com"
            )
        # Kept for now: the bucket's own name on the end, as the dashboard shows
        # the address, is removed once the bucket is known, below.
        path = parts.path.strip("/")
        return f"https://{host}" + (f"/{path}" if path else "")

    @field_validator("bucket")
    @classmethod
    def require_bucket_name(cls, bucket: str | None) -> str | None:
        if bucket is not None and not re.fullmatch(
            r"[a-z0-9][a-z0-9-]{1,61}[a-z0-9]", bucket
        ):
            raise ValueError("bucket must be an R2 bucket name, such as veloraug-dev")
        return bucket

    @model_validator(mode="after")
    def all_or_none(self) -> "R2Settings":
        given = [
            self.endpoint,
            self.bucket,
            self.access_key_id,
            self.secret_access_key,
        ]
        if any(v is not None for v in given) and not all(v is not None for v in given):
            raise ValueError(
                "Set VELORAUG_R2_ENDPOINT, VELORAUG_R2_BUCKET, "
                "VELORAUG_R2_ACCESS_KEY_ID and VELORAUG_R2_SECRET_ACCESS_KEY "
                "together, or none of them"
            )
        if self.endpoint is not None:
            parts = urlsplit(self.endpoint)
            path = parts.path.strip("/")
            if path and path != self.bucket:
                raise ValueError(
                    "endpoint must be https://<account ID>.r2.cloudflarestorage.com, "
                    f"without /{path} on the end"
                )
            # The dashboard shows the address with the bucket on the end.
            self.endpoint = f"https://{parts.hostname}"
        return self

    @property
    def configured(self) -> bool:
        return self.endpoint is not None


class R2Store:
    """The bucket, through R2's S3-compatible API, with boto3."""

    def __init__(self, settings: R2Settings) -> None:
        import boto3
        from boto3.s3.transfer import TransferConfig
        from botocore.config import Config

        self.bucket = settings.bucket
        self.client = boto3.client(
            "s3",
            endpoint_url=settings.endpoint,
            aws_access_key_id=settings.access_key_id.get_secret_value(),
            aws_secret_access_key=settings.secret_access_key.get_secret_value(),
            region_name="auto",
            config=Config(
                # Only the checksums S3 requires, so newer boto3 defaults
                # can't send headers R2 doesn't accept.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                retries={"max_attempts": 5, "mode": "standard"},
                connect_timeout=10,
                read_timeout=120,
                # The default 10 is fewer than the upload workers can use.
                max_pool_connections=MAX_CONNECTIONS,
            ),
        )
        # Originals up to 50 GB go up in 64 MB parts, 4 at a time.
        self.transfer = TransferConfig(
            multipart_threshold=64 * 1024**2,
            multipart_chunksize=64 * 1024**2,
            max_concurrency=4,
        )
        self.multipart_threshold = self.transfer.multipart_threshold

    def upload(
        self,
        path: Path,
        key: str,
        content_type: str,
        cache_control: str | None = None,
        infrequent: bool = False,
        sha256: str | None = None,
    ) -> None:
        extra = {"ContentType": content_type}
        if cache_control:
            extra["CacheControl"] = cache_control
        if infrequent:
            extra["StorageClass"] = "STANDARD_IA"
        if sha256:
            extra["Metadata"] = {"sha256": sha256}
        self.client.upload_file(
            str(path), self.bucket, key, ExtraArgs=extra, Config=self.transfer
        )

    def list(self, prefix: str) -> dict[str, tuple[int, str | None]]:
        found: dict[str, tuple[int, str | None]] = {}
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=prefix
        )
        for page in pages:
            for item in page.get("Contents", []):
                etag = (item.get("ETag") or "").strip('"') or None
                found[item["Key"]] = (item["Size"], etag)
        return found

    def read_range(self, key: str, start: int, length: int) -> bytes:
        response = self.client.get_object(
            Bucket=self.bucket, Key=key, Range=f"bytes={start}-{start + length - 1}"
        )
        return response["Body"].read()

    def size(self, key: str) -> int | None:
        from botocore.exceptions import ClientError

        try:
            return self.client.head_object(Bucket=self.bucket, Key=key)["ContentLength"]
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") in ("404", "NoSuchKey"):
                return None
            raise

    def download(self, key: str, path: Path) -> None:
        self.client.download_file(self.bucket, key, str(path), Config=self.transfer)

    def read_url(self, key: str) -> str:
        """A private address to read one object for ten minutes, for FFprobe
        to measure a file from its index without downloading all of it."""
        return self.client.generate_presigned_url(
            "get_object", Params={"Bucket": self.bucket, "Key": key}, ExpiresIn=600
        )

    def storage_class(self, key: str) -> str:
        head = self.client.head_object(Bucket=self.bucket, Key=key)
        return head.get("StorageClass", "STANDARD")

    def delete_prefix(self, prefix: str) -> int:
        deletable(prefix)
        deleted = 0
        pages = self.client.get_paginator("list_objects_v2").paginate(
            Bucket=self.bucket, Prefix=prefix
        )
        for page in pages:
            keys = [{"Key": item["Key"]} for item in page.get("Contents", [])]
            if keys:
                self.client.delete_objects(
                    Bucket=self.bucket, Delete={"Objects": keys, "Quiet": True}
                )
                deleted += len(keys)
        return deleted


@dataclass(frozen=True)
class Quality:
    name: str
    width: int
    height: int
    bandwidth: int


_STREAM = re.compile(r"#EXT-X-STREAM-INF:(?P<attrs>.*)")


def read_master(path: Path) -> list[Quality]:
    """The qualities a master playlist lists, from FFmpeg's own figures."""
    return parse_master(path.read_text(encoding="utf-8"))


def parse_master(text: str) -> list[Quality]:
    """The qualities in a master playlist's text."""
    lines = text.splitlines()
    qualities = []
    for index, line in enumerate(lines):
        match = _STREAM.match(line)
        if not match:
            continue
        attrs = dict(re.findall(r'([A-Z-]+)=("[^"]*"|[^,]*)', match.group("attrs")))
        width, height = (int(n) for n in attrs["RESOLUTION"].split("x"))
        playlist = next(x for x in lines[index + 1 :] if x and not x.startswith("#"))
        qualities.append(
            Quality(playlist.split("/")[0], width, height, int(attrs["BANDWIDTH"]))
        )
    return qualities


def ladder_height(quality: Quality) -> int:
    """The quality's rung, 360 to 1080, from its folder name."""
    return int(quality.name.rstrip("p"))


# A playlist may only name a plain file in its own folder.
_PLAIN_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,99}")
_MAP_URI = re.compile(r'#EXT-X-MAP:.*?URI="([^"]*)"')
# Bytes read back from each sampled range of an object sent in parts.
SAMPLE_BYTES = 1024**2
SAMPLES = 6


@dataclass
class Sent:
    """One file sent: where from, its size and digests."""

    path: Path
    size: int
    md5: str
    sha256: str


@dataclass
class Verification:
    """What the R2 check found. `problems` empty means publishable."""

    problems: list[str] = field(default_factory=list)
    md5_checked: int = 0
    ranges_checked: int = 0
    size_only: int = 0
    unexpected: int = 0


def digests(path: Path) -> tuple[str, str]:
    """The file's MD5 and SHA-256, read once."""
    md5, sha = hashlib.md5(usedforsecurity=False), hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(1024**2):
            md5.update(chunk)
            sha.update(chunk)
    return md5.hexdigest(), sha.hexdigest()


def playlist_files(text: str) -> list[str]:
    """The files a quality's playlist names: its init file, then chunks."""
    names = list(_MAP_URI.findall(text))
    names += [
        line.strip()
        for line in text.splitlines()
        if line.strip() and not line.startswith("#")
    ]
    return names


def hls_problems(out: Path, qualities: list[Quality]) -> list[str]:
    """What is wrong with the converted files, before any is sent."""
    if not qualities:
        return ["The master playlist names no quality."]
    problems = []
    for quality in qualities:
        folder = out / quality.name
        playlist = folder / "index.m3u8"
        if not _PLAIN_NAME.fullmatch(quality.name) or not playlist.is_file():
            problems.append(f"{quality.name} has no playlist.")
            continue
        text = playlist.read_text(encoding="utf-8")
        if "#EXT-X-ENDLIST" not in text:
            problems.append(f"{quality.name}'s playlist isn't finished.")
        named = playlist_files(text)
        if not any(not name.startswith("init") for name in named):
            problems.append(f"{quality.name}'s playlist names no chunks.")
        for name in named:
            if not _PLAIN_NAME.fullmatch(name):
                problems.append(f"{quality.name}'s playlist names {name[:60]!r}.")
            elif not (folder / name).is_file():
                problems.append(f"{quality.name}'s playlist names missing {name}.")
    return problems


def sample_offsets(size: int, samples: int = SAMPLES, width: int = SAMPLE_BYTES):
    """Where to read back an object sent in parts: the start, the end and
    evenly between, each `width` bytes or the whole file if smaller."""
    if size <= width:
        return [(0, size)] if size else []
    last = size - width
    points = {round(last * i / (samples - 1)) for i in range(samples)}
    return [(start, width) for start in sorted(points)]


def verify_remote(store: Store, prefix: str, sent: dict[str, Sent]) -> Verification:
    """Checks R2 holds every object sent, intact. See the module's notes."""
    result = Verification()
    listed = store.list(prefix + "/")
    for key, local in sent.items():
        found = listed.get(key)
        short = "/".join(key.rsplit("/", 2)[-2:])
        if found is None:
            result.problems.append(f"R2 has no {short}.")
            continue
        size, etag = found
        if size != local.size:
            result.problems.append(
                f"R2 has {size} bytes for {short} instead of {local.size}."
            )
            continue
        if local.size < store.multipart_threshold:
            if etag and re.fullmatch(r"[0-9a-f]{32}", etag):
                result.md5_checked += 1
                if etag != local.md5:
                    result.problems.append(f"R2's copy of {short} differs.")
            else:
                result.size_only += 1
            continue
        with local.path.open("rb") as file:
            for start, length in sample_offsets(local.size):
                file.seek(start)
                if store.read_range(key, start, length) != file.read(length):
                    result.problems.append(f"R2's copy of {short} differs.")
                    break
                result.ranges_checked += 1
    result.unexpected = len(set(listed) - set(sent))
    return result


class Publisher:
    def __init__(
        self,
        database: Database,
        store: Store,
        upload_dir: Path,
        output_dir: Path,
        upload_workers: int = UPLOAD_WORKERS,
    ) -> None:
        self.database = database
        self.store = store
        self.upload_dir = upload_dir
        self.output_dir = output_dir
        self.upload_workers = upload_workers

    def _item(self, original_id: uuid.UUID) -> uuid.UUID:
        """The item the original belongs to. Its R2 folder is still called
        movies/, so files published before items existed keep their paths."""
        with self.database.anonymous() as conn:
            (item_id,) = conn.execute(
                "select item_id from public.media_originals where id = %s",
                (original_id,),
            ).fetchone()
        return item_id

    def publish(
        self,
        original_id: uuid.UUID,
        on_progress: Callable[[int], None] | None = None,
    ) -> None:
        """Sends the converted files to R2, checks them, and makes the
        original ready. on_progress hears the share of bytes sent, 0 to 99."""
        item_id = self._item(original_id)
        out = self.output_dir / str(original_id)
        source = self.upload_dir / str(original_id)
        if not (out / "master.m3u8").is_file() or not source.is_file():
            raise PublishError("The converted files or the original are missing.")
        qualities = read_master(out / "master.m3u8")
        problems = hls_problems(out, qualities)
        if problems:
            raise PublishError("The converted files aren't whole: " + problems[0])
        prefix = f"movies/{item_id}/{original_id}"
        if any(p.is_symlink() for p in out.rglob("*")):
            # Never upload what a link points at, which could be any file.
            raise PublishError("The converted files contain a symbolic link.")

        sent: dict[str, Sent] = {}
        total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) or 1

        def upload(path: Path, key: str) -> Sent:
            # In a pool thread: hashing and sending only. What was sent is
            # recorded, and progress reported, by the calling thread.
            md5, sha256 = digests(path)
            self.store.upload(
                path,
                key,
                CONTENT_TYPES[path.suffix],
                sha256=sha256,
                cache_control=IMMUTABLE,
            )
            return Sent(path, path.stat().st_size, md5, sha256)

        def record(key: str, result: Sent) -> None:
            sent[key] = result
            if on_progress is not None:
                done = sum(s.size for s in sent.values())
                on_progress(min(99, done * 100 // total))

        def send_all(files: list[tuple[Path, str]], workers: int) -> None:
            """Sends the files, `workers` at a time. Each is recorded as it
            finishes. The first failure stops what hasn't started, waits
            for what has, and is raised."""
            if workers <= 1 or len(files) <= 1:
                for path, key in files:
                    record(key, upload(path, key))
                return
            with ThreadPoolExecutor(
                max_workers=workers, thread_name_prefix="r2-upload"
            ) as pool:
                pending = {pool.submit(upload, path, key): key for path, key in files}
                try:
                    for future in as_completed(pending):
                        record(pending[future], future.result())
                except BaseException:
                    pool.shutdown(wait=True, cancel_futures=True)
                    raise

        chunks, large, playlists = [], [], []
        for quality in qualities:
            folder = out / quality.name
            for path in sorted(p for p in folder.iterdir() if p.is_file()):
                entry = (path, f"{prefix}/{quality.name}/{path.name}")
                if path.name == "index.m3u8":
                    playlists.append(entry)
                elif path.stat().st_size >= self.store.multipart_threshold:
                    large.append(entry)
                else:
                    chunks.append(entry)
        # A large file, such as download.mp4, already goes up in parts, 4 at
        # a time, each held in memory: so one such file at a time.
        send_all(large, 1)
        send_all(chunks, self.upload_workers)
        # Each playlist only once every file it names is there, and the
        # master last of all.
        send_all(playlists, self.upload_workers)
        send_all([(out / "master.m3u8", f"{prefix}/master.m3u8")], 1)
        # Since 19 November 2026 the original isn't sent: the owner keeps
        # their own copy, and 1080p is close enough to convert again from.

        check = verify_remote(self.store, prefix, sent)
        if check.problems:
            more = len(check.problems) - 1
            raise PublishError(
                check.problems[0] + (f" ({more} more problem(s))" if more else "")
            )
        logger.info(
            "original %s verified in R2: %s by MD5, %s by read-back, "
            "%s by size only, %s other object(s) under its folder",
            original_id,
            check.md5_checked,
            check.ranges_checked,
            check.size_only,
            check.unexpected,
        )

        with self.database.anonymous() as conn:
            for quality in qualities:
                # The streamed chunks only: the download file is the same
                # video again.
                size = sum(
                    p.stat().st_size
                    for p in (out / quality.name).iterdir()
                    if p.name != DOWNLOAD_FILE
                )
                conn.execute(
                    """
                    insert into public.media_renditions
                      (original_id, height, width, bandwidth, size_bytes)
                    values (%s, %s, %s, %s, %s)
                    on conflict (original_id, height) do nothing
                    """,
                    (
                        original_id,
                        ladder_height(quality),
                        quality.width,
                        quality.bandwidth,
                        size,
                    ),
                )
            # The new original takes over. The old one is removed next.
            replaced = conn.execute(
                """
                update public.media_originals
                set state = 'removing', updated_at = now()
                where item_id = %s and state = 'ready' and id <> %s
                returning id
                """,
                (item_id, original_id),
            ).fetchall()
            conn.execute(
                """
                update public.media_originals
                set state = 'ready', ready_at = now(), updated_at = now(), reason = null
                where id = %s
                """,
                (original_id,),
            )
        for (old,) in replaced:
            logger.info("original %s replaced by %s", old, original_id)

        # Only after the commit above: every file is in R2 and the original
        # is ready. A crash here leaves local files whose original is ready,
        # with local_cleaned_at unset, which the storage report lists.
        cleaned = remove_tree(out)
        try:
            source.unlink(missing_ok=True)
            source.with_name(source.name + ".info").unlink(missing_ok=True)
        except OSError as error:
            cleaned = False
            logger.warning("original %s: source not deleted: %s", original_id, error)
        if cleaned:
            with self.database.anonymous() as conn:
                conn.execute(
                    "update public.media_originals set local_cleaned_at = now() "
                    "where id = %s",
                    (original_id,),
                )
        logger.info(
            "original %s published: %s objects, %s",
            original_id,
            len(sent),
            ", ".join(q.name for q in qualities),
        )

    def remove(self, original_id: uuid.UUID) -> int:
        """Deletes an original's files from R2 and this computer, and marks it
        'removed'. Infrequent Access still bills an original for 30 days."""
        item_id = self._item(original_id)
        deleted = self.store.delete_prefix(f"movies/{item_id}/{original_id}/")
        deleted += self.store.delete_prefix(f"originals/{original_id}")
        # This computer's copies go before it is marked removed: if one can't
        # be deleted, it stays 'removing' and the whole removal is tried
        # again, rather than its row being purged with the file left behind.
        remove_tree(self.output_dir / str(original_id), strict=True)
        source = self.upload_dir / str(original_id)
        source.unlink(missing_ok=True)
        source.with_name(source.name + ".info").unlink(missing_ok=True)
        with self.database.anonymous() as conn:
            conn.execute(
                "delete from public.media_renditions where original_id = %s",
                (original_id,),
            )
            conn.execute(
                """
                update public.media_originals set state = 'removed', updated_at = now()
                where id = %s
                """,
                (original_id,),
            )
        logger.info("original %s removed: %s objects deleted", original_id, deleted)
        return deleted
