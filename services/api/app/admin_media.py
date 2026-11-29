"""Admin → Storage & media: the media disk, the conversion queue, alerts and
cleanup, and the few actions admins may take on them.

Read-only, apart from four actions, each audit-logged and done in the
database by a narrow function that checks the caller is an admin
(migration 0026):
- pause or resume new uploads;
- retry a failed original (back to the queue);
- discard a failed or queued original (the worker then deletes its files);
- ask for a cleanup of named eligible categories. The worker does it, and
  only if cleanup is enabled on the server: this API has no media folders,
  by design, and never deletes a file itself.

Nothing returned names a path, a bucket, a signed URL or a credential: IDs,
titles, sizes, states, times and failure codes only.
"""

import logging
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query, status
from psycopg.errors import InsufficientPrivilege, UniqueViolation
from pydantic import BaseModel, Field, StringConstraints

from app import audit
from app.admin import AdminUser, EditorDatabase, Images, editing

logger = logging.getLogger("veloraug.admin")
router = APIRouter(prefix="/api/v1/admin/media", tags=["admin"])

# What the dashboard's jobs list shows by default: everything not finished.
ACTIVE = (
    "uploading",
    "received",
    "checking",
    "converting",
    "publishing",
    "removing",
    "failed",
)
STATES = (*ACTIVE, "ready", "refused", "removed")
REQUESTABLE = (
    "published_leftover",
    "removed_leftover",
    "refused_leftover",
    "stale_workspace",
    "expired_upload",
    "quarantine_expired",
)
# The worker writes its snapshot every minute; older than this, it's silent.
WORKER_SILENT_SECONDS = 300


class Capacity(BaseModel):
    sampled_at: datetime
    age_seconds: int
    free_bytes: int
    total_bytes: int
    used_pct: float
    active_uploads: int
    active_owed_bytes: int
    stale_uploads: int
    stale_owed_bytes: int


class TrendPoint(BaseModel):
    at: datetime
    used_pct: float


class Admission(BaseModel):
    paused: bool
    reason: str | None
    changed_at: datetime | None
    changed_by: str | None


class StateCount(BaseModel):
    state: str
    count: int
    bytes: int


class FailureCount(BaseModel):
    state: str
    code: str
    count: int


class FiringAlert(BaseModel):
    key: str
    severity: str
    summary: str
    since: datetime


class PreviewRow(BaseModel):
    category: str
    verdict: str
    entries: int
    bytes: int
    requestable: bool


class CleanupRequest(BaseModel):
    id: int
    requested_at: datetime
    categories: list[str]
    status: str
    detail: str | None
    bytes_freed: int | None
    finished_at: datetime | None


class CleanupAction(BaseModel):
    at: datetime
    status: str
    action: str
    category: str
    name: str
    bytes: int


class StorageOut(BaseModel):
    capacity: Capacity | None
    # The worker wrote its snapshot recently.
    worker_ok: bool
    trend: list[TrendPoint]
    admission: Admission
    queue: list[StateCount]
    failures: list[FailureCount]
    oldest_waiting_seconds: int | None
    deferred: int
    ready_last_24h: int
    alerts: list[FiringAlert]
    preview: list[PreviewRow]
    preview_at: datetime | None
    requests: list[CleanupRequest]
    actions: list[CleanupAction]


class Job(BaseModel):
    id: UUID
    item_id: UUID
    edition_id: UUID
    title: str
    kind: str
    season: int | None
    episode: int | None
    poster_url: str | None
    state: str
    size_bytes: int
    duration_seconds: float | None
    width: int | None
    height: int | None
    progress: int | None
    eta_seconds: int | None
    queue_position: int | None
    attempts: int
    failure_code: str | None
    reason: str | None
    next_attempt_at: datetime | None
    created_at: datetime
    updated_at: datetime
    can_retry: bool
    can_discard: bool


class JobsOut(BaseModel):
    jobs: list[Job]
    total: int


Reason = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]


class AdmissionIn(BaseModel):
    paused: bool
    reason: Reason | None = None


class CleanupIn(BaseModel):
    categories: list[Literal[REQUESTABLE]] = Field(min_length=1, max_length=6)


def _storage(conn) -> StorageOut:
    row = conn.execute(
        """
        select sampled_at, extract(epoch from now() - sampled_at)::int,
               free_bytes, total_bytes, active_uploads, active_owed_bytes,
               stale_uploads, stale_owed_bytes
        from public.media_capacity where id = 1
        """
    ).fetchone()
    capacity = None
    if row:
        at, age, free, total, active, owed, stale, stale_owed = row
        capacity = Capacity(
            sampled_at=at,
            # The snapshot's time is set a minute early: see Worker.capacity.
            age_seconds=max(0, age - 60),
            free_bytes=free,
            total_bytes=total,
            used_pct=round(100 * (total - free) / total, 1),
            active_uploads=active,
            active_owed_bytes=owed,
            stale_uploads=stale,
            stale_owed_bytes=stale_owed,
        )
    trend = [
        TrendPoint(at=at, used_pct=round(100 * (total - free) / total, 1))
        for at, free, total in conn.execute(
            """
            select sampled_at, free_bytes, total_bytes
            from public.media_capacity_history
            where sampled_at > now() - interval '7 days'
            order by sampled_at
            """
        )
    ]
    paused, reason, changed_at, changed_by = conn.execute(
        "select paused, reason, changed_at, changed_by "
        "from public.media_admission where id = 1"
    ).fetchone() or (False, None, None, None)
    queue = [
        StateCount(state=s, count=n, bytes=b)
        for s, n, b in conn.execute(
            """
            select state, count(*), coalesce(sum(size_bytes), 0)
            from public.media_originals
            where state not in ('ready', 'removed', 'refused')
            group by state order by state
            """
        )
    ]
    failures = [
        FailureCount(state=s, code=c, count=n)
        for s, c, n in conn.execute(
            """
            select state, failure_code, count(*) from public.media_originals
            where failure_code is not null
              and state in ('received', 'publishing', 'removing', 'failed')
            group by state, failure_code order by count(*) desc limit 20
            """
        )
    ]
    oldest, deferred, ready = conn.execute(
        """
        select extract(epoch from now() - min(created_at)
                 filter (where state = 'received'))::int,
               count(*) filter (where state = 'received'
                                 and next_attempt_at > now()),
               count(*) filter (where state = 'ready'
                                 and ready_at > now() - interval '24 hours')
        from public.media_originals
        where state in ('received', 'ready')
        """
    ).fetchone()
    alerts = [
        FiringAlert(key=k, severity=s, summary=m, since=t)
        for k, s, m, t in conn.execute(
            """
            select key, severity, summary, first_seen_at from public.media_alerts
            where firing order by severity = 'critical' desc, first_seen_at
            """
        )
    ]
    preview_rows = conn.execute(
        """
        select category, verdict, entries, bytes, sampled_at
        from public.media_cleanup_preview
        order by verdict, bytes desc
        """
    ).fetchall()
    preview = [
        PreviewRow(
            category=c, verdict=v, entries=n, bytes=b, requestable=c in REQUESTABLE
        )
        for c, v, n, b, _ in preview_rows
    ]
    requests = [
        CleanupRequest(
            id=i,
            requested_at=at,
            categories=list(cats),
            status=st,
            detail=d,
            bytes_freed=freed,
            finished_at=done,
        )
        for i, at, cats, st, d, freed, done in conn.execute(
            """
            select id, requested_at, categories, status, detail, bytes_freed,
                   finished_at
            from public.media_cleanup_requests order by id desc limit 5
            """
        )
    ]
    actions = [
        CleanupAction(at=at, status=st, action=a, category=c, name=n, bytes=b)
        for at, st, a, c, n, b in conn.execute(
            """
            select created_at, status, action, category, name, bytes
            from public.media_cleanup_actions order by id desc limit 10
            """
        )
    ]
    return StorageOut(
        capacity=capacity,
        worker_ok=capacity is not None and capacity.age_seconds < WORKER_SILENT_SECONDS,
        trend=trend,
        admission=Admission(
            paused=paused, reason=reason, changed_at=changed_at, changed_by=changed_by
        ),
        queue=queue,
        failures=failures,
        oldest_waiting_seconds=oldest,
        deferred=deferred,
        ready_last_24h=ready,
        alerts=alerts,
        preview=preview,
        preview_at=max((r[4] for r in preview_rows), default=None),
        requests=requests,
        actions=actions,
    )


@router.get("/storage")
def storage(user: AdminUser, db: EditorDatabase) -> StorageOut:
    """The media disk, the queue by state, firing alerts and cleanup."""
    with editing(db, user) as conn:
        return _storage(conn)


@router.get("/jobs")
def jobs(
    user: AdminUser,
    db: EditorDatabase,
    images: Images,
    state: Annotated[list[Literal[STATES]] | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> JobsOut:
    """Originals, newest change first, with their progress and why they wait
    or failed. Only unfinished ones unless states are asked for."""
    states = list(state or ACTIVE)
    with editing(db, user) as conn:
        (total,) = conn.execute(
            "select count(*) from public.media_originals where state = any(%s)",
            (states,),
        ).fetchone()
        rows = conn.execute(
            """
            select o.id, i.id, e.id, e.display_title, e.kind, i.season, i.episode,
                   coalesce(e.poster_path, s.poster_path),
                   o.state, o.size_bytes, o.duration_seconds, o.width, o.height,
                   case when o.state in ('converting', 'publishing')
                        then o.progress end,
                   case when o.state in ('converting', 'publishing')
                             and o.progress between 1 and 99
                        then ceil(extract(epoch from o.progress_at - o.updated_at)
                                  * (100 - o.progress) / o.progress)::int end,
                   case when o.state = 'received'
                             and (o.next_attempt_at is null
                                  or o.next_attempt_at <= now()) then (
                     select count(*) from public.media_originals q
                     where q.state = 'received' and q.created_at <= o.created_at
                       and (q.next_attempt_at is null or q.next_attempt_at <= now())
                   )::int end,
                   o.attempts, o.failure_code, o.reason, o.next_attempt_at,
                   o.created_at, o.updated_at,
                   coalesce(o.lease_expires_at > now(), false)
            from public.media_originals o
            join public.items i on i.id = o.item_id
            join public.editions e on e.id = i.edition_id
            left join public.sources s on s.id = e.source_id
            where o.state = any(%s)
            order by o.updated_at desc, o.id
            limit %s offset %s
            """,
            (states, limit, offset),
        ).fetchall()
    found = []
    for r in rows:
        (
            oid,
            item,
            edition,
            title,
            kind,
            season,
            episode,
            poster,
            st,
            size,
            duration,
            width,
            height,
            progress,
            eta,
            position,
            attempts,
            code,
            reason,
            next_at,
            created,
            updated,
            leased,
        ) = r
        found.append(
            Job(
                id=oid,
                item_id=item,
                edition_id=edition,
                title=title,
                kind=kind,
                season=season,
                episode=episode,
                poster_url=images.poster(poster),
                state=st,
                size_bytes=size,
                duration_seconds=float(duration) if duration is not None else None,
                width=width,
                height=height,
                progress=progress,
                eta_seconds=eta,
                queue_position=position,
                attempts=attempts,
                failure_code=code,
                reason=reason,
                next_attempt_at=next_at,
                created_at=created,
                updated_at=updated,
                can_retry=st == "failed",
                can_discard=st == "failed" or (st == "received" and not leased),
            )
        )
    return JobsOut(jobs=found, total=total)


def _call(db, user, sql: str, params) -> object:
    try:
        with editing(db, user) as conn:
            return conn.execute(sql, params).fetchone()[0]
    except InsufficientPrivilege:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "This account isn't an admin."
        ) from None


@router.post("/admission")
def set_admission(user: AdminUser, db: EditorDatabase, body: AdmissionIn) -> Admission:
    """Pauses or resumes new uploads. Uploads already started carry on."""
    if body.paused and not body.reason:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, "Say why uploads are paused: admins see it."
        )
    with editing(db, user) as conn:
        conn.execute(
            """
            update public.media_admission
            set paused = %s, reason = %s, changed_at = now(), changed_by = %s
            where id = 1
            """,
            (
                body.paused,
                body.reason if body.paused else None,
                f"admin:{user.user_id}",
            ),
        )
        paused, reason, at, by = conn.execute(
            "select paused, reason, changed_at, changed_by "
            "from public.media_admission where id = 1"
        ).fetchone()
    audit.event(
        "admin.uploads_paused" if body.paused else "admin.uploads_resumed",
        admin_id=user.user_id,
    )
    logger.info("Admin %s %s uploads", user.user_id, "paused" if paused else "resumed")
    return Admission(paused=paused, reason=reason, changed_at=at, changed_by=by)


@router.post("/originals/{original_id}/retry", status_code=204)
def retry(original_id: UUID, user: AdminUser, db: EditorDatabase) -> None:
    """A failed original back to the queue, attempts reset. Its source is
    kept on failure; if it is gone, the worker says so."""
    if not _call(db, user, "select public.media_retry_original(%s)", (original_id,)):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only a failed video can be retried."
        )
    audit.event("admin.media_retried", admin_id=user.user_id)
    logger.info("Admin %s retried original %s", user.user_id, original_id)


@router.post("/originals/{original_id}/discard", status_code=204)
def discard(original_id: UUID, user: AdminUser, db: EditorDatabase) -> None:
    """A failed, or queued and not yet started, original is removed: the
    worker deletes its upload. Its draft stays, for a new upload."""
    if not _call(db, user, "select public.media_discard_original(%s)", (original_id,)):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only a failed video, or one waiting that hasn't started, can be "
            "discarded.",
        )
    audit.event("admin.media_discarded", admin_id=user.user_id)
    logger.info("Admin %s discarded original %s", user.user_id, original_id)


@router.post("/cleanup", status_code=202)
def request_cleanup(
    user: AdminUser, db: EditorDatabase, body: CleanupIn
) -> CleanupRequest:
    """Asks the worker to clean these eligible categories. It does so only if
    cleanup is enabled on the server; otherwise the request says refused.
    One request at a time."""
    categories = sorted(set(body.categories))
    try:
        request_id = _call(
            db, user, "select public.media_request_cleanup(%s)", (categories,)
        )
    except UniqueViolation:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "A cleanup is already waiting or running."
        ) from None
    audit.event("admin.cleanup_requested", admin_id=user.user_id, count=len(categories))
    logger.info("Admin %s asked for cleanup of %s", user.user_id, ", ".join(categories))
    with editing(db, user) as conn:
        at, st = conn.execute(
            "select requested_at, status from public.media_cleanup_requests "
            "where id = %s",
            (request_id,),
        ).fetchone()
    return CleanupRequest(
        id=request_id,
        requested_at=at,
        categories=categories,
        status=st,
        detail=None,
        bytes_freed=None,
        finished_at=None,
    )
