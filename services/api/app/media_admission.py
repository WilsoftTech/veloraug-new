"""Disk-aware upload admission, for the pre-create hook.

The hooks can't see the media disk, so the media worker writes what it sees to
media_capacity every minute: free and total bytes, and the bytes still owed
by uploads in progress. Before a new upload is accepted, the hook takes an
advisory lock, reads that, adds the uploads accepted since it was written,
and works out what the disk would have left:

    projected free = free
                   - bytes still owed by active uploads
                   - declared size of uploads accepted since the snapshot
                   - workspace for the largest waiting conversion, or this one
                   - this upload's size

The lock is held until the hook's transaction, which also inserts the new
upload's row, commits. So two uploads starting together are decided one
after the other, and the second sees the first.

Nothing is stored as a separate reservation, so nothing can leak: an upload
stops counting when it finishes (its bytes are then on disk), is removed, or
goes quiet for longer than reservation_idle_seconds.

Levels, by projected use of the media disk:
- normal: admitted;
- warning (warn_pct): admitted, and logged;
- restricted (restrict_pct): admitted only if the file is at most
  restricted_max_upload_bytes and few uploads are open;
- full (critical_pct, or projected free below reserve_bytes): refused, 507.
Also refused: when paused by an admin (503), when the snapshot is missing or
older than stale_seconds so the disk can't be judged (503), and when
max_open_uploads are already in progress (503).

Modes: "off" skips all of it; "observe", the default, decides and logs what
it would refuse but admits everything except a manual pause; "enforce"
refuses. Uploads already in progress are never affected: their bytes go
through tusd's PATCH, which doesn't reach this hook.

This is separate from the worker's own conversion admission
(media_worker.Worker.claim), which uses a much smaller reserve, so a full
upload allowance never stops queued films from converting.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

GIB = 1024**3
# A fixed key for pg_advisory_xact_lock: "veloraug" in ASCII.
ADMISSION_LOCK = 0x76656C6F72617567

PAUSED = (
    "Uploads are paused by VeloraUG's admins. They will start again when "
    "uploads are resumed."
)
CANT_CHECK = (
    "VeloraUG can't check its storage right now, so uploads wait. Try again "
    "in a few minutes."
)
FULL = (
    "VeloraUG's storage is nearly full, so new uploads wait until films "
    "already uploaded have been published. Try again later."
)
RESTRICTED = (
    "VeloraUG's storage is getting full, so only smaller files are taken for "
    "now, a few at a time. Try this one later."
)
BUSY = "Too many uploads are in progress. This one will start when others finish."


class AdmissionSettings(BaseSettings):
    """VELORAUG_MEDIA_ADMISSION_* environment variables, for the hooks."""

    model_config = SettingsConfigDict(
        env_prefix="VELORAUG_MEDIA_ADMISSION_",
        env_ignore_empty=True,
        hide_input_in_errors=True,
    )

    mode: Literal["off", "observe", "enforce"] = "observe"
    warn_pct: float = Field(70, ge=1, le=100)
    restrict_pct: float = Field(80, ge=1, le=100)
    critical_pct: float = Field(90, ge=1, le=100)
    # The free space new uploads may never take. Conversions have their own,
    # smaller reserve, so queued films keep converting.
    reserve_bytes: int = Field(100 * GIB, ge=0)
    output_ratio: float = Field(3.5, ge=1, le=20)
    restricted_max_upload_bytes: int = Field(4 * GIB, ge=1)
    max_open_uploads: int = Field(20, ge=1)
    restricted_max_open_uploads: int = Field(2, ge=1)
    stale_seconds: int = Field(300, ge=60)

    def policy(self) -> "AdmissionPolicy":
        return AdmissionPolicy(**self.model_dump())


@dataclass(frozen=True)
class AdmissionPolicy:
    mode: str = "observe"
    warn_pct: float = 70
    restrict_pct: float = 80
    critical_pct: float = 90
    reserve_bytes: int = 100 * GIB
    output_ratio: float = 3.5
    restricted_max_upload_bytes: int = 4 * GIB
    max_open_uploads: int = 20
    restricted_max_open_uploads: int = 2
    stale_seconds: int = 300


@dataclass(frozen=True)
class Snapshot:
    """What the worker last saw, plus what was accepted since."""

    age_seconds: float
    free_bytes: int
    total_bytes: int
    active_uploads: int
    active_owed_bytes: int
    new_uploads: int = 0
    new_declared_bytes: int = 0
    largest_queued_bytes: int = 0


@dataclass(frozen=True)
class Decision:
    admit: bool
    level: str  # normal, warning, restricted, full, paused, unknown, busy
    reason: str | None = None  # an audit reason code, when refused
    status: int = 201
    message: str | None = None
    projected_free_bytes: int | None = None
    projected_pct: float | None = None


def decide(
    policy: AdmissionPolicy, size: int, snapshot: Snapshot | None, paused: bool
) -> Decision:
    """Whether an upload of `size` bytes fits. Never touches the database."""
    if paused:
        return Decision(False, "paused", "admission_paused", 503, PAUSED)
    if snapshot is None or snapshot.age_seconds > policy.stale_seconds:
        return Decision(False, "unknown", "capacity_stale", 503, CANT_CHECK)
    owed = snapshot.active_owed_bytes + snapshot.new_declared_bytes
    workspace = int(max(snapshot.largest_queued_bytes, size) * policy.output_ratio)
    free = snapshot.free_bytes - owed - workspace - size
    pct = 100 * (snapshot.total_bytes - free) / snapshot.total_bytes
    open_uploads = snapshot.active_uploads + snapshot.new_uploads
    seen = dict(projected_free_bytes=free, projected_pct=round(pct, 1))
    if free < policy.reserve_bytes or pct >= policy.critical_pct:
        return Decision(False, "full", "storage_full", 507, FULL, **seen)
    if open_uploads >= policy.max_open_uploads:
        return Decision(False, "busy", "too_many_uploads", 503, BUSY, **seen)
    if pct >= policy.restrict_pct:
        if (
            size > policy.restricted_max_upload_bytes
            or open_uploads >= policy.restricted_max_open_uploads
        ):
            return Decision(
                False, "restricted", "storage_restricted", 507, RESTRICTED, **seen
            )
        return Decision(True, "restricted", **seen)
    if pct >= policy.warn_pct:
        return Decision(True, "warning", **seen)
    return Decision(True, "normal", **seen)


def gather(conn, size: int) -> tuple[Snapshot | None, bool]:
    """Takes the admission lock and reads what decide() needs, in the hook's
    transaction. The lock is released when that transaction ends."""
    conn.execute("select pg_advisory_xact_lock(%s)", (ADMISSION_LOCK,))
    (paused,) = conn.execute(
        "select paused from public.media_admission where id = 1"
    ).fetchone() or (False,)
    row = conn.execute(
        """
        select sampled_at, extract(epoch from now() - sampled_at),
               free_bytes, total_bytes, active_uploads, active_owed_bytes
        from public.media_capacity where id = 1
        """
    ).fetchone()
    if row is None:
        return None, bool(paused)
    sampled_at, age, free, total, active, owed = row
    new_count, new_bytes, largest = conn.execute(
        """
        select count(*) filter (where state = 'uploading' and created_at > %(at)s),
               coalesce(sum(size_bytes) filter (
                 where state = 'uploading' and created_at > %(at)s), 0),
               coalesce(max(size_bytes) filter (
                 where state in ('received', 'checking', 'converting')), 0)
        from public.media_originals
        where state in ('uploading', 'received', 'checking', 'converting')
        """,
        {"at": sampled_at},
    ).fetchone()
    return (
        Snapshot(
            age_seconds=float(age),
            free_bytes=free,
            total_bytes=total,
            active_uploads=active,
            active_owed_bytes=owed,
            new_uploads=new_count,
            new_declared_bytes=new_bytes,
            largest_queued_bytes=largest,
        ),
        bool(paused),
    )


def set_paused(conn, paused: bool, reason: str | None, by: str) -> None:
    conn.execute(
        """
        update public.media_admission
        set paused = %s, reason = %s, changed_at = now(), changed_by = %s
        where id = 1
        """,
        (paused, (reason or None) and reason[:200], by[:100]),
    )


def status(conn) -> tuple[bool, str | None, datetime, str | None]:
    return conn.execute(
        "select paused, reason, changed_at, changed_by "
        "from public.media_admission where id = 1"
    ).fetchone()
