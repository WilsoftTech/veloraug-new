"""Remediation plan Phase 8, on the local staging stand-in (compose.yaml here):
recovery, kill and load tests against the real images, with real FFmpeg, a
real tusd and a real S3-compatible store. Results and their limits are in
docs/operations/STAGING_RECOVERY_TESTS.md.

    services/api/.venv/bin/python infra/staging/run.py            # everything
    services/api/.venv/bin/python infra/staging/run.py --only kill_worker_converting
    services/api/.venv/bin/python infra/staging/run.py --keep     # leave it running

Run from the repository root, with Docker. It builds the stack from scratch,
tears it down at the end (volumes too), and writes one JSON line per
scenario to --out. Every scenario ends with the same checks: every
published film is whole in the store (app.media_reconcile), nothing is
left on the media volume that shouldn't be (app.media_ops report), and
nothing is stuck mid-stage.

Never point it at production: every address below is 127.0.0.1 or a
container on its own network, and the passwords are local placeholders.
"""

import argparse
import base64
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[2]
API = ROOT / "services" / "api"
COMPOSE = ["docker", "compose", "-f", str(ROOT / "infra" / "staging" / "compose.yaml")]
ADMIN_URL = "postgresql://postgres:staging-admin-not-secret@127.0.0.1:15433/postgres"
MEDIA_PASSWORD = "staging-media-not-secret"
HOOK_SECRET = "staging-hook-secret-not-secret-0123456789"
TUS = ("127.0.0.1", 18081)
S3 = {
    "endpoint": "http://127.0.0.1:17071",
    "bucket": "veloraug-staging",
    "key": "staging-key",
    "secret": "staging-secret-not-secret-0123456789",
}
MIB = 1024**2

# db_support sets the database up as Neon's is, on whatever server this
# names: here, staging's own Postgres, never the tests' one.
os.environ["VELORAUG_TEST_ADMIN_URL"] = ADMIN_URL
sys.path.insert(0, str(API))

import psycopg
from app.upload_keys import key_hash
from scripts.create_app_role import ensure_app_role, scram_verifier
from tests import db_support

# What the ops report may show on a quiet, healthy volume. Anything else is
# a leak: a file that outlived its original, or one no original owns.
ALLOWED_ON_DISK = {"leased", "active_upload", "failed_source", "removing", "needed"}


# --- Docker -------------------------------------------------------------------


def compose(*args, env=None, check=True, quiet=True):
    run_env = {**os.environ, **(env or {})}
    result = subprocess.run(
        [*COMPOSE, *args], env=run_env, capture_output=quiet, text=True, check=False
    )
    if check and result.returncode != 0:
        raise RuntimeError(f"compose {' '.join(args)}: {result.stderr[-2000:]}")
    return result


def worker_tool(*args) -> subprocess.CompletedProcess:
    """An app module inside the running worker, through staging's entry."""
    return compose(
        "exec",
        "-T",
        "media-worker",
        "python",
        "/srv/staging/entry.py",
        *args,
        check=False,
    )


def logs(service: str, since: str) -> str:
    return compose("logs", "--no-log-prefix", "--since", since, service).stdout


# --- The database -------------------------------------------------------------


OWNER_URL = None


def sql(query, params=(), one=False):
    # Some scenarios stop Postgres: the harness waits it out, up to a minute.
    for attempt in range(60):
        try:
            with psycopg.connect(OWNER_URL, connect_timeout=5) as conn:
                cursor = conn.execute(query, params)
                if cursor.description is None:
                    return None
                return cursor.fetchone() if one else cursor.fetchall()
        except psycopg.OperationalError:
            if attempt == 59:
                raise
            time.sleep(1)


def new_key() -> str:
    """An upload key for a new draft film, as the admin screens make one."""
    text = base64.urlsafe_b64encode(os.urandom(24)).decode()
    with psycopg.connect(OWNER_URL) as conn:
        item = db_support.new_item(conn)
        conn.execute(
            """
            insert into public.upload_keys (item_id, key_hash, label, expires_at)
            values (%s, %s, 'Staging', now() + interval '1 day')
            """,
            (item, key_hash(text)),
        )
    return text


def original(original_id):
    return sql(
        """
        select state, progress, attempts, failure_code, lease_owner,
               lease_expires_at > now()
        from public.media_originals where id = %s
        """,
        (original_id,),
        one=True,
    )


def wait_for(what, test, timeout=600, every=1.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = test()
        if value:
            return value
        time.sleep(every)
    raise TimeoutError(f"waited {timeout} s for {what}")


def wait_state(original_id, states, timeout=900, min_progress=None):
    states = (states,) if isinstance(states, str) else states

    def reached():
        row = original(original_id)
        if row is None or row[0] not in states:
            return None
        if min_progress is not None and (row[1] or 0) < min_progress:
            return None
        return row

    return wait_for(f"{original_id} to be {'/'.join(states)}", reached, timeout)


# --- tus, as the browser speaks it --------------------------------------------


AUTH = "Basic " + base64.b64encode(f"tusd:{HOOK_SECRET}".encode()).decode()


def _request(method, path, headers, body=None):
    conn = http.client.HTTPConnection(*TUS, timeout=60)
    try:
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        return response.status, dict(response.getheaders()), response.read()
    finally:
        conn.close()


def tus_create(key: str, size: int, name="film.mp4"):
    """(status, upload path or None, body)."""
    meta = "filename " + base64.b64encode(name.encode()).decode()
    status, headers, body = _request(
        "POST",
        "/files/",
        {
            "Tus-Resumable": "1.0.0",
            "Upload-Length": str(size),
            "Upload-Metadata": meta,
            "Upload-Key": key,
            "Authorization": AUTH,
        },
    )
    location = headers.get("Location")
    return status, urlsplit(location).path if location else None, body


def tus_offset(path: str) -> int:
    status, headers, _ = _request(
        "HEAD", path, {"Tus-Resumable": "1.0.0", "Authorization": AUTH}
    )
    if status != 200:
        raise RuntimeError(f"HEAD {status}")
    return int(headers["Upload-Offset"])


def tus_send(path: str, data: bytes, start: int, chunk=4 * MIB, stop_at=None):
    """Sends data from `start`. Stops early, returning the offset, once at or
    past stop_at bytes. Raises on a refused PATCH. A dropped connection is
    resumed from the offset tusd reports, as a browser's tus client does, at
    most `retries` times in a row."""
    offset = start
    retries = 5
    while offset < len(data):
        if stop_at is not None and offset >= stop_at:
            return offset
        piece = data[offset : offset + chunk]
        try:
            status, headers, body = _request(
                "PATCH",
                path,
                {
                    "Tus-Resumable": "1.0.0",
                    "Upload-Offset": str(offset),
                    "Content-Type": "application/offset+octet-stream",
                    "Authorization": AUTH,
                },
                piece,
            )
        except (OSError, http.client.HTTPException):
            if retries == 0:
                raise
            retries -= 1
            time.sleep(1)
            offset = resume_offset(path)
            continue
        retries = 5
        if status != 204:
            raise RuntimeError(f"PATCH {status}: {body[:200]!r}")
        offset = int(headers["Upload-Offset"])
    return offset


def _offset_or_none(path: str):
    """The offset, plus one so that 0 still counts as an answer, or None."""
    try:
        return tus_offset(path) + 1
    except (OSError, http.client.HTTPException, RuntimeError):
        return None


def tusd_ready(timeout=120):
    """Waits until tusd answers an OPTIONS request. Docker Desktop's port
    forwarding drops the first connections to a newly started container, and
    a dropped POST can't be safely repeated: it may have spent the key."""

    def answers():
        try:
            return _request("OPTIONS", "/files/", {"Tus-Resumable": "1.0.0"})[0] in (
                200,
                204,
            )
        except (OSError, http.client.HTTPException):
            return False

    wait_for("tusd to answer", answers, timeout)


def resume_offset(path: str) -> int:
    """Where to resume, asking until tusd answers: after a restart, Docker's
    port forwarding can drop the first requests."""
    return wait_for("tusd", lambda: _offset_or_none(path), 60) - 1


def tus_delete(path: str) -> int:
    status, _, _ = _request(
        "DELETE", path, {"Tus-Resumable": "1.0.0", "Authorization": AUTH}
    )
    return status


def upload(film: Path, key=None, stop_at=None):
    """A whole upload, or one cut off at stop_at bytes. (original ID, path)."""
    key = key or new_key()
    data = film.read_bytes()
    status, path, body = tus_create(key, len(data), film.name)
    if status != 201:
        raise RuntimeError(f"create {status}: {body[:200]!r}")
    tus_send(path, data, 0, stop_at=stop_at)
    return uuid.UUID(path.rsplit("/", 1)[1]), path


# --- Test films ---------------------------------------------------------------


def make_films(folder: Path, specs) -> list[Path]:
    """Synthetic films, made by the worker image's own FFmpeg: moving test
    pictures and a tone, so every frame and second differs."""
    films = []
    for name, seconds, height in specs:
        target = folder / name
        if not target.exists():
            width = height * 16 // 9
            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--network",
                    "none",
                    "-v",
                    f"{folder}:/films",
                    "veloraug-media-worker:staging",
                    "ffmpeg",
                    "-v",
                    "error",
                    "-y",
                    "-f",
                    "lavfi",
                    "-i",
                    f"testsrc2=size={width}x{height}:rate=25",
                    "-f",
                    "lavfi",
                    "-i",
                    "sine=frequency=330",
                    "-t",
                    str(seconds),
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-b:v",
                    "3M",
                    "-c:a",
                    "aac",
                    "-shortest",
                    "-f",
                    "mp4",
                    f"/films/{name}",
                ],
                check=True,
            )
        films.append(target)
    return films


# --- The checks every scenario ends with ---------------------------------------


def settle(timeout=900):
    """Waits until no original is mid-stage, then checks everything."""

    def quiet():
        (busy,) = sql(
            """
            select count(*) from public.media_originals
            where state in ('received', 'checking', 'converting', 'publishing',
                            'removing')
            """,
            one=True,
        )
        return busy == 0

    wait_for("the queue to empty", quiet, timeout, every=2)
    return check_all()


def check_all() -> dict:
    problems = []
    reconcile = worker_tool("app.media_reconcile", "--json")
    if reconcile.returncode not in (0, 1):
        problems.append(f"reconcile couldn't run: {reconcile.stderr[-300:]}")
        found = {}
    else:
        found = json.loads(reconcile.stdout)
        for finding in found["findings"]:
            if finding["category"].startswith("ready_") and finding["category"] not in (
                "ready_extra",
            ):
                problems.append(f"published film not whole: {finding}")
    report = worker_tool("app.media_ops", "report", "--json", "--entries")
    if report.returncode != 0:
        problems.append(f"ops report failed: {report.stderr[-300:]}")
        entries = []
    else:
        entries = json.loads(report.stdout)["entries"]
    leaked = [
        (e["folder"], e["name"], e["category"])
        for e in entries
        if e["category"] not in ALLOWED_ON_DISK
    ]
    if leaked:
        problems.append(f"files left behind: {leaked}")
    stuck = sql(
        """
        select id, state from public.media_originals
        where state in ('checking', 'converting') and lease_expires_at > now()
        """
    )
    duplicates = sql(
        """
        select original_id, count(*) from public.media_renditions
        group by original_id having count(*) > 4
        """
    )
    if duplicates:
        problems.append(f"too many renditions: {duplicates}")
    states = dict(
        sql("select state, count(*) from public.media_originals group by state")
    )
    return {
        "problems": problems,
        "stuck": [str(s) for s in stuck],
        "states": states,
        "objects": found.get("objects"),
        "ready_films": found.get("ready_films"),
        "local_entries": len(entries),
    }


def plays(original_id) -> dict:
    """Downloads one published film from the store and decodes all of it,
    stream and download files, with FFmpeg and no network. The nearest this
    stand-in gets to the players."""
    import boto3
    from botocore.config import Config

    (item_id,) = sql(
        "select item_id from public.media_originals where id = %s",
        (original_id,),
        one=True,
    )
    client = boto3.client(
        "s3",
        endpoint_url=S3["endpoint"],
        aws_access_key_id=S3["key"],
        aws_secret_access_key=S3["secret"],
        region_name="auto",
        # The store may have only just come back from an outage scenario.
        config=Config(retries={"max_attempts": 10, "mode": "standard"}),
    )
    prefix = f"movies/{item_id}/{original_id}/"
    with tempfile.TemporaryDirectory() as folder:
        paginator = client.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=S3["bucket"], Prefix=prefix):
            for item in page.get("Contents", []):
                target = Path(folder) / item["Key"][len(prefix) :]
                target.parent.mkdir(parents=True, exist_ok=True)
                client.download_file(S3["bucket"], item["Key"], str(target))
        qualities = sorted(p.name for p in Path(folder).iterdir() if p.is_dir())
        script = "ffmpeg -v error -i /m/master.m3u8 -map 0 -f null - && " + " && ".join(
            f"ffmpeg -v error -i /m/{q}/download.mp4 -f null -" for q in qualities
        )
        result = subprocess.run(
            [
                "docker",
                "run",
                "--rm",
                "--network",
                "none",
                "-v",
                f"{folder}:/m:ro",
                "veloraug-media-worker:staging",
                "sh",
                "-c",
                script,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    return {
        "qualities": qualities,
        "decoded": result.returncode == 0 and not result.stderr.strip(),
        "errors": result.stderr[-500:],
    }


# --- Scenarios ----------------------------------------------------------------


class Context:
    def __init__(self, films):
        self.films = films

    def film(self, n=0):
        return self.films[n % len(self.films)]


def baseline(ctx):
    started = time.monotonic()
    original_id, _ = upload(ctx.film(0))
    row = wait_state(original_id, "ready")
    return {
        "seconds_to_ready": round(time.monotonic() - started),
        "attempts": row[2],
        "playback": plays(original_id),
    }


def kill_tusd_mid_upload(ctx):
    """tusd dies partway through an upload; the browser resumes it."""
    film = ctx.film(1)
    data = film.read_bytes()
    original_id, path = upload(film, stop_at=len(data) // 2)
    compose("kill", "-s", "SIGKILL", "tusd-storage")
    compose("start", "tusd-storage")
    wait_for("tusd", lambda: _alive(path), timeout=60)
    resumed_from = tus_offset(path)
    tus_send(path, data, resumed_from)
    row = wait_state(original_id, "ready")
    return {"resumed_from": resumed_from, "size": len(data), "attempts": row[2]}


def _alive(path):
    try:
        tus_offset(path)
        return True
    except Exception:  # noqa: BLE001 - not up yet
        return False


def hook_missed(ctx):
    """The hook listener is down when an upload finishes: tusd can't say so.
    The worker finds the complete file itself."""
    film = ctx.film(2)
    data = film.read_bytes()
    original_id, path = upload(film, stop_at=len(data) - 1)
    compose("stop", "media-hooks")
    tus_send(path, data, resume_offset(path))
    compose("start", "media-hooks")
    row = wait_state(original_id, "ready")
    return {"attempts": row[2]}


def _kill_during(ctx, n, state, service, restart, min_progress=10):
    original_id, _ = upload(ctx.film(n))
    seen = wait_state(original_id, state, min_progress=min_progress)
    started = time.monotonic()
    compose("kill", "-s", "SIGKILL", service)
    if restart == "start":
        compose("start", service)
    else:
        compose("up", "-d", "--force-recreate", "--no-deps", service)
    after = wait_for("the original to move on", lambda: _moved(original_id), 120)
    row = wait_state(original_id, "ready")
    return original_id, {
        "killed_at": f"{seen[0]} {seen[1]}%",
        "restart": restart,
        "seen_after": after,
        "seconds_to_ready": round(time.monotonic() - started),
        "attempts": row[2],
        "failure_code_after_kill": after[3],
    }


def _moved(original_id):
    row = original(original_id)
    # Back in the queue, or taken up again by a worker.
    if row[0] in ("received", "ready") or (row[5] and row[1] is not None):
        return list(row[:4])
    return None


def kill_worker_converting(ctx):
    """SIGKILL, and Docker restarts the same container: the worker takes its
    own lease back at start-up."""
    _, result = _kill_during(ctx, 3, "converting", "media-worker", "start")
    return result


def kill_worker_converting_replaced(ctx):
    """SIGKILL, and a new container replaces it: it waits for the lease."""
    _, result = _kill_during(ctx, 4, "converting", "media-worker", "recreate")
    return result


def kill_converter_converting(ctx):
    """FFmpeg's container dies mid-film. The worker sees the converter go."""
    _, result = _kill_during(ctx, 5, "converting", "media-converter", "start")
    return result


def _publishing_held(original_id):
    """Catches a publish in the act. Against a store on the same computer a
    small film publishes in about a second, too fast to hit. So the store is
    frozen (docker pause) just before conversion ends: the publish starts,
    sends its first request and waits for an answer. Frozen, the store's
    connections stay open and silent, like a slow network. The caller
    unpauses it."""
    wait_state(original_id, "converting", min_progress=30)
    compose("pause", "s3")
    row = wait_state(original_id, "publishing", timeout=300)
    time.sleep(3)
    return row


def _store_down_before_publishing(original_id):
    """Stops the store just before conversion ends, so the publish finds it
    gone (connection refused) from its first file."""
    wait_state(original_id, "converting", min_progress=30)
    compose("stop", "s3")


def kill_worker_publishing(ctx):
    """SIGKILL in the middle of sending a file; a new container replaces it,
    waits for the lease, and publishes the film whole."""
    original_id, _ = upload(ctx.film(6))
    seen = _publishing_held(original_id)
    started = time.monotonic()
    compose("kill", "-s", "SIGKILL", "media-worker")
    compose("unpause", "s3")
    compose("up", "-d", "--force-recreate", "--no-deps", "media-worker")
    row = wait_state(original_id, "ready")
    return {
        "killed_at": f"{seen[0]} {seen[1]}%",
        "seconds_to_ready": round(time.monotonic() - started),
        "attempts": row[2],
        "playback": plays(original_id),
    }


def stop_worker_gracefully(ctx):
    """docker stop, as a deploy does (#44): handed back, uncounted, and the
    next worker takes it at once."""
    out = {}
    for state, n in (("converting", 7), ("publishing", 8)):
        original_id, _ = upload(ctx.film(n))
        if state == "converting":
            wait_state(original_id, state, min_progress=5)
        else:
            _publishing_held(original_id)
            # The file under way finishes once the store answers again.
            threading.Timer(3, compose, args=("unpause", "s3")).start()
        started = time.monotonic()
        compose("stop", "media-worker")
        stopped = round(time.monotonic() - started, 1)
        row = original(original_id)
        compose("start", "media-worker")
        done = wait_state(original_id, "ready")
        out[state] = {
            "stop_seconds": stopped,
            "after_stop": list(row[:5]),
            "seconds_to_ready_after_start": round(time.monotonic() - started - stopped),
            "attempts_at_end": done[2],
        }
    return out


def storage_outage_while_publishing(ctx):
    """The store is down when the publish starts, for about 40 s."""
    original_id, _ = upload(ctx.film(9))
    _store_down_before_publishing(original_id)
    time.sleep(40)
    during = original(original_id)
    alerts = [
        line for line in logs("media-worker", "2m").splitlines() if "alert:" in line
    ]
    compose("start", "s3")
    row = wait_state(original_id, "ready")
    return {
        "during": list(during[:4]),
        "alerts": alerts[-3:],
        "attempts": row[2],
        "playback": plays(original_id),
    }


def storage_outage_gives_up(ctx):
    """The store is away for longer than the publish attempts last: the film
    fails with its files kept, never half-ready; requeued, it publishes."""
    original_id, _ = upload(ctx.film(10))
    _store_down_before_publishing(original_id)
    failed = wait_state(original_id, "failed", timeout=900)
    kept = worker_tool("app.media_ops", "report", "--json", "--entries")
    on_disk = [
        e["folder"]
        for e in json.loads(kept.stdout)["entries"]
        if e["name"].startswith(str(original_id))
    ]
    compose("start", "s3")
    requeue = worker_tool(
        "app.media_ops", "requeue-failed", "--code", failed[3], "--apply"
    )
    row = wait_state(original_id, "ready")
    return {
        "failed_with": failed[3],
        "attempts_when_failed": failed[2],
        "kept_on_disk": sorted(on_disk),
        "requeue_exit": requeue.returncode,
        "attempts_at_end": row[2],
    }


def database_outage_converting(ctx):
    original_id, _ = upload(ctx.film(11))
    wait_state(original_id, "converting", min_progress=10)
    compose("stop", "db")
    time.sleep(30)
    compose("start", "db")
    row = wait_state(original_id, "ready")
    return {"attempts": row[2]}


def database_outage_publishing(ctx):
    """Postgres goes away mid-publish, so the final commit can't happen."""
    original_id, _ = upload(ctx.film(12))
    _publishing_held(original_id)
    compose("stop", "db")
    compose("unpause", "s3")  # the files go up; the commit can't
    time.sleep(45)
    compose("start", "db")
    row = wait_state(original_id, "ready")
    return {"attempts": row[2], "playback": plays(original_id)}


def host_reboot(ctx):
    """Everything is killed at once, mid-upload and mid-conversion."""
    converting, _ = upload(ctx.film(13))
    wait_state(converting, "converting", min_progress=10)
    film = ctx.film(14)
    data = film.read_bytes()
    uploading, path = upload(film, stop_at=len(data) // 3)
    compose("kill", "-s", "SIGKILL")
    compose("up", "-d", "--wait")
    tusd_ready()
    tus_send(path, data, resume_offset(path))
    a = wait_state(converting, "ready")
    b = wait_state(uploading, "ready")
    return {"converting_attempts": a[2], "uploading_attempts": b[2]}


def burst_refusal(ctx):
    """Uploads declaring 3× the headroom, all at once, with admission
    enforcing. The worker is stopped so the capacity snapshot holds still."""
    size = 100 * MIB
    headroom = 1536 * MIB
    compose("stop", "media-worker")
    (free,) = sql("select free_bytes from public.media_capacity where id = 1", one=True)
    reserve = free - headroom
    env = {"ADMISSION_MODE": "enforce", "ADMISSION_RESERVE_BYTES": str(reserve)}
    compose("up", "-d", "--wait", "--no-deps", "media-hooks", env=env)
    # Each admitted upload leaves: free - n*size (owed) - 3.5*size (workspace)
    # - size (itself) >= reserve.
    expected = int((headroom - 3.5 * size) // size)
    keys = [new_key() for _ in range(3 * headroom // size)]
    answers = [None] * len(keys)

    def create(i):
        answers[i] = tus_create(keys[i], size)

    threads = [threading.Thread(target=create, args=(i,)) for i in range(len(keys))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    admitted = [a for a in answers if a[0] == 201]
    refused = [a for a in answers if a[0] != 201]
    codes = sorted({a[0] for a in refused})
    message = refused[0][2].decode().strip() if refused else ""
    # A refused key is never spent: it works once there's room.
    (unspent,) = sql(
        "select count(*) from public.upload_keys where key_hash = any(%s) "
        "and used_at is null",
        ([key_hash(k) for k in keys],),
        one=True,
    )
    for _, path, _ in admitted:
        tus_delete(path)
    compose("up", "-d", "--wait", "--no-deps", "media-hooks")
    compose("start", "media-worker")
    return {
        "declared": len(keys),
        "expected_admitted": expected,
        "admitted": len(admitted),
        "refused": len(refused),
        "refusal_codes": codes,
        "message": message,
        "refused_keys_unspent": unspent,
        "exact": len(admitted) == expected and unspent == len(refused),
    }


def disk_emergency(ctx):
    """The worker's conversion reserve set above the free space, as on a
    nearly full disk: it claims nothing, while a film already converted
    still publishes, which frees space. Then the reserve comes back. The disk
    alert's thresholds are lowered too, since this disk is nearly empty: it
    must fire, and say what to do."""
    publishing, _ = upload(ctx.film(15))
    _store_down_before_publishing(publishing)  # holds it in publishing
    wait_state(publishing, "publishing")
    (free,) = sql("select free_bytes from public.media_capacity where id = 1", one=True)
    env = {
        "CONVERSION_RESERVE_BYTES": str(free + 50 * 1024**3),
        "ALERT_DISK_WARNING_PCT": "1",
        "ALERT_DISK_CRITICAL_PCT": "2",
    }
    compose("up", "-d", "--no-deps", "--force-recreate", "media-worker", env=env)
    waiting, _ = upload(ctx.film(16))
    wait_state(waiting, "received")
    compose("start", "s3")
    wait_state(publishing, "ready")
    time.sleep(20)
    held = original(waiting)
    alerts = [
        line for line in logs("media-worker", "3m").splitlines() if "alert:" in line
    ]
    compose("up", "-d", "--no-deps", "--force-recreate", "media-worker")
    row = wait_state(waiting, "ready")
    return {
        "held": list(held[:4]),
        "published_meanwhile": True,
        "alerts": alerts[-5:],
        "attempts_at_end": row[2],
    }


def bulk(ctx, count=12, uploaders=3):
    """A small bulk upload: `count` films over `uploaders` parallel uploads,
    converted and published as they come. Measures the pipeline end to end
    on this computer."""
    started = time.monotonic()
    ids, errors = [], []
    lock = threading.Lock()
    queue = list(range(count))

    def uploader():
        while True:
            with lock:
                if not queue:
                    return
                n = queue.pop()
            try:
                original_id, _ = upload(ctx.film(n))
                with lock:
                    ids.append(original_id)
            except Exception as error:  # noqa: BLE001 - recorded
                with lock:
                    errors.append(str(error)[:200])

    threads = [threading.Thread(target=uploader) for _ in range(uploaders)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    uploaded = time.monotonic() - started
    for original_id in ids:
        wait_state(original_id, "ready", timeout=3600)
    total = time.monotonic() - started
    (attempts,) = sql(
        "select coalesce(sum(attempts), 0) from public.media_originals "
        "where id = any(%s)",
        (ids,),
        one=True,
    )
    return {
        "films": len(ids),
        "upload_errors": errors,
        "upload_seconds": round(uploaded),
        "total_seconds": round(total),
        "films_per_hour": round(len(ids) * 3600 / total, 1),
        "attempts": attempts,
    }


SCENARIOS = [
    baseline,
    kill_tusd_mid_upload,
    hook_missed,
    kill_worker_converting,
    kill_worker_converting_replaced,
    kill_converter_converting,
    kill_worker_publishing,
    stop_worker_gracefully,
    storage_outage_while_publishing,
    storage_outage_gives_up,
    database_outage_converting,
    database_outage_publishing,
    host_reboot,
    burst_refusal,
    disk_emergency,
    bulk,
]


# --- Setup and the run -------------------------------------------------------


def set_up():
    global OWNER_URL
    compose("down", "-v", "--remove-orphans", check=False)
    compose("build", quiet=False)
    compose("up", "-d", "--wait", "db", "s3")
    OWNER_URL = db_support.create_test_database()
    with psycopg.connect(OWNER_URL) as conn:
        # The migrations need the API's role to exist; staging never uses it.
        ensure_app_role(conn, "staging-app-not-secret")
    db_support.migrate(OWNER_URL)
    with psycopg.connect(OWNER_URL) as conn:
        verifier = scram_verifier(MEDIA_PASSWORD)
        conn.execute(f"alter role veloraug_media login password '{verifier}'")
    compose("up", "-d", "--wait")
    tusd_ready()
    # Admission needs the worker's first capacity snapshot.
    wait_for(
        "the first capacity snapshot",
        lambda: sql("select 1 from public.media_capacity where id = 1"),
        120,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", nargs="*", help="scenario names")
    parser.add_argument("--keep", action="store_true", help="leave the stack up")
    parser.add_argument(
        "--films", default=str(Path(tempfile.gettempdir()) / "veloraug-staging-films")
    )
    parser.add_argument(
        "--out",
        default=str(
            ROOT / "docs" / "operations" / "benchmarks" / "staging-recovery.jsonl"
        ),
    )
    args = parser.parse_args()

    chosen = [s for s in SCENARIOS if not args.only or s.__name__ in args.only]
    set_up()
    films_dir = Path(args.films)
    films_dir.mkdir(parents=True, exist_ok=True)
    # 17 distinct films, 40 to 104 s, 720p and 480p: small enough for a
    # laptop's Docker, long enough that each stage can be caught in the act.
    specs = [
        (f"film-{n:02d}.mp4", 40 + 4 * n, 720 if n % 3 else 480) for n in range(17)
    ]
    ctx = Context(make_films(films_dir, specs))
    revision = subprocess.run(
        ["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    failures = 0
    try:
        with open(args.out, "a", encoding="utf-8") as out:
            for scenario in chosen:
                name = scenario.__name__
                print(f"== {name}", flush=True)
                started = time.monotonic()
                record = {
                    "scenario": name,
                    "at": datetime.now(UTC).isoformat(timespec="seconds"),
                    "commit": revision,
                }
                try:
                    record["result"] = scenario(ctx)
                    record["checks"] = settle()
                    record["passed"] = not record["checks"]["problems"]
                except Exception as error:  # noqa: BLE001 - recorded, then on
                    record["error"] = f"{type(error).__name__}: {error}"[:1000]
                    record["passed"] = False
                    try:
                        record["checks"] = check_all()
                    except Exception as check_error:  # noqa: BLE001
                        record["checks"] = {"error": str(check_error)[:300]}
                record["seconds"] = round(time.monotonic() - started)
                failures += not record["passed"]
                out.write(json.dumps(record, default=str) + "\n")
                out.flush()
                print(json.dumps(record, default=str, indent=1), flush=True)
    finally:
        if not args.keep:
            compose("down", "-v", "--remove-orphans", check=False)
    print(f"{len(chosen) - failures} of {len(chosen)} passed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
