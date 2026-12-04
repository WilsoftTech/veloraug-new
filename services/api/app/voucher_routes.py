"""Gift vouchers' routes: admins make, list, resend and revoke them, and
viewers see and redeem their own. See app/vouchers.py and migration 0025.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)
from pydantic import BaseModel, Field, StringConstraints

from app import passes, ratelimit, vouchers
from app.admin import AdminUser, EditorDatabase
from app.admin_billing import mask_email
from app.auth import VerifiedUser, current_user
from app.mailer import Mailer
from app.pass_routes import EntitlementOut, _entitlement_out
from app.viewer_routes import AppDatabase

logger = logging.getLogger("veloraug.vouchers")

admin_router = APIRouter(prefix="/api/v1/admin/billing", tags=["admin"])
router = APIRouter(prefix="/api/v1/me/gifts", tags=["passes"])

Viewer = Annotated[VerifiedUser, Depends(current_user)]

# Redeeming by code: a few tries, so codes can't be guessed. By tapping one
# of the viewer's own: more.
REDEEM_CODE = ratelimit.Limit(10, 60 * 60)
REDEEM_TAP = ratelimit.Limit(20, 60)
MOST_RECIPIENTS = 50
EMAIL_NOT_SET_UP = "Email isn't set up on the server, so it can't be sent."


def _now() -> datetime:
    return datetime.now(UTC)


def _mail(request: Request) -> tuple[Mailer, str] | None:
    mailer: Mailer | None = request.app.state.mailer
    if mailer is None:
        return None
    return mailer, request.app.state.settings.public_app_url


# --- Admins ------------------------------------------------------------------


class VoucherIn(BaseModel):
    user_ids: list[UUID] = Field(min_length=1, max_length=MOST_RECIPIENTS)
    plan_id: Annotated[str, StringConstraints(pattern=r"^[a-z_]{2,20}$")]
    days: int = Field(ge=1, le=90)
    redeem_within_days: int = Field(default=30, ge=1, le=365)
    note: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
        ]
        | None
    ) = None
    # The free-days settings unless given.
    max_devices: int | None = Field(default=None, ge=1, le=passes.MAX_DEVICES)
    max_streams: int | None = Field(default=None, ge=1, le=passes.MAX_STREAMS)


VoucherState = Literal["available", "redeemed", "expired", "revoked"]


class AdminVoucher(BaseModel):
    id: UUID
    user_id: UUID
    contact: str | None
    plan_id: str
    plan_name: str
    days: int
    max_devices: int
    max_streams: int
    note: str | None
    redeem_by: datetime
    created_at: datetime
    created_by: UUID
    state: VoucherState
    redeemed_at: datetime | None
    revoked_at: datetime | None
    # pending, sending, sent or failed.
    email_state: str
    email_attempts: int
    email_sent_at: datetime | None


ADMIN_VOUCHER = """
select v.id, v.recipient, a.email, v.plan_id, pp.display_name, v.days,
  v.max_devices, v.max_streams, v.note, v.redeem_by, v.created_at, v.created_by,
  case when v.redeemed_at is not null then 'redeemed'
       when v.revoked_at is not null then 'revoked'
       when v.redeem_by <= now() then 'expired'
       else 'available' end,
  v.redeemed_at, v.revoked_at, v.email_state, v.email_attempts, v.email_sent_at
from public.vouchers v
join public.pass_plans pp on pp.id = v.plan_id
left join lateral public.account_by_id(v.recipient) a on true
"""


def _voucher(row) -> AdminVoucher:
    fields = list(AdminVoucher.model_fields)
    values = dict(zip(fields, row, strict=True))
    values["contact"] = mask_email(values["contact"])
    return AdminVoucher(**values)


def _one(conn, voucher_id: UUID) -> AdminVoucher:
    row = conn.execute(ADMIN_VOUCHER + " where v.id = %s", (voucher_id,)).fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "There's no such voucher.")
    return _voucher(row)


@admin_router.post(
    "/vouchers",
    status_code=status.HTTP_201_CREATED,
    responses={404: {"description": "No such plan, or account."}},
)
def create_vouchers(
    body: VoucherIn,
    request: Request,
    background: BackgroundTasks,
    user: AdminUser,
    db: EditorDatabase,
) -> list[AdminVoucher]:
    """A voucher for each account chosen, each emailed to its account with
    its own code, after this answers. Never a payment: revenue is
    untouched."""
    recipients = list(dict.fromkeys(body.user_ids))
    redeem_by = _now() + timedelta(days=body.redeem_within_days)
    with db.as_user(user.user_id) as conn:
        if not conn.execute(
            "select 1 from public.pass_plans where id = %s", (body.plan_id,)
        ).fetchone():
            raise HTTPException(status.HTTP_404_NOT_FOUND, "There's no such plan.")
        known = {
            row[0]
            for row in conn.execute(
                "select a.user_id from unnest(%s::uuid[]) r(id), "
                "lateral public.account_by_id(r.id) a",
                (recipients,),
            )
        }
        missing = len([r for r in recipients if r not in known])
        if missing:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                f"{missing} of the accounts chosen don't exist.",
            )
        made = vouchers.create(
            conn,
            admin_id=user.user_id,
            recipients=recipients,
            plan_id=body.plan_id,
            days=body.days,
            redeem_by=redeem_by,
            note=body.note,
            max_devices=body.max_devices,
            max_streams=body.max_streams,
        )
        out = [_one(conn, m.voucher_id) for m in made]
    mail = _mail(request)
    if mail is not None:
        for m in made:
            background.add_task(
                vouchers.send_email,
                request.app.state.editor_database,
                user.user_id,
                m.voucher_id,
                *mail,
            )
    else:
        logger.warning("Vouchers made, but email isn't set up: their emails wait")
    logger.info("Admin %s made %s vouchers", user.user_id, len(made))
    return out


@admin_router.get("/vouchers")
def list_vouchers(
    request: Request,
    background: BackgroundTasks,
    user: AdminUser,
    db: EditorDatabase,
    user_id: UUID | None = None,
    state: VoucherState | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[AdminVoucher]:
    """Vouchers, newest first: all, one account's, or in one state. Emails
    not yet sent are tried again after this answers."""
    where, params = [], []
    if user_id is not None:
        where.append("v.recipient = %s")
        params.append(user_id)
    with db.as_user(user.user_id) as conn:
        rows = conn.execute(
            ADMIN_VOUCHER
            + (" where " + " and ".join(where) if where else "")
            + " order by v.created_at desc limit %s",
            (*params, 500 if state else limit),
        ).fetchall()
    found = [_voucher(r) for r in rows]
    if state is not None:
        found = [v for v in found if v.state == state][:limit]
    mail = _mail(request)
    if mail is not None:
        background.add_task(
            vouchers.retry_emails,
            request.app.state.editor_database,
            user.user_id,
            *mail,
        )
    return found


@admin_router.post(
    "/vouchers/{voucher_id}/resend",
    responses={
        404: {"description": "No such voucher."},
        409: {"description": "Redeemed, revoked or past its date."},
        503: {"description": EMAIL_NOT_SET_UP},
    },
)
def resend_voucher(
    voucher_id: UUID, request: Request, user: AdminUser, db: EditorDatabase
) -> AdminVoucher:
    """Emails the voucher again, with a new code: the last one stops
    working. Answers once the email has been tried."""
    mail = _mail(request)
    if mail is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, EMAIL_NOT_SET_UP)
    with db.as_user(user.user_id) as conn:
        before = _one(conn, voucher_id)
    if before.state != "available":
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"This voucher is {before.state}."
        )
    vouchers.send_email(
        request.app.state.editor_database,
        user.user_id,
        voucher_id,
        *mail,
        resend=True,
    )
    with db.as_user(user.user_id) as conn:
        return _one(conn, voucher_id)


@admin_router.post(
    "/vouchers/{voucher_id}/revoke",
    responses={
        404: {"description": "No such voucher."},
        409: {"description": "Already redeemed or revoked."},
    },
)
def revoke_voucher(
    voucher_id: UUID, user: AdminUser, db: EditorDatabase
) -> AdminVoucher:
    """Stops a voucher not yet redeemed from being redeemed."""
    with db.as_user(user.user_id) as conn:
        before = _one(conn, voucher_id)
        if not vouchers.revoke(conn, voucher_id, user.user_id):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This voucher was redeemed: revoke its pass in the account's "
                "Passes instead."
                if before.state == "redeemed"
                else f"This voucher is {before.state}.",
            )
        return _one(conn, voucher_id)


# --- Viewers -----------------------------------------------------------------


class GiftOut(BaseModel):
    id: UUID
    plan_name: str
    days: int
    max_devices: int
    max_streams: int
    note: str | None
    redeem_by: datetime
    created_at: datetime
    state: VoucherState
    redeemed_at: datetime | None


class RedeemCode(BaseModel):
    code: Annotated[str, StringConstraints(min_length=1, max_length=40)]


class Redeemed(BaseModel):
    # The pass the voucher made.
    entitlement: EntitlementOut


REFUSED = {
    "not_found": (status.HTTP_404_NOT_FOUND, "There's no such gift on your account."),
    "redeemed": (status.HTTP_409_CONFLICT, "This gift has already been redeemed."),
    "expired": (status.HTTP_409_CONFLICT, "This gift's redeem-by date has passed."),
    "revoked": (status.HTTP_409_CONFLICT, "This gift was withdrawn."),
}


@router.get("")
def my_gifts(user: Viewer, db: AppDatabase) -> list[GiftOut]:
    """The viewer's gifts, newest first, and whether each can be redeemed."""
    with db.as_user(user.user_id) as conn:
        found = vouchers.gifts(conn, user.user_id, _now())
    return [GiftOut(**g.__dict__) for g in found]


def _redeemed(conn, user_id: UUID, outcome: str, pass_id: UUID | None) -> Redeemed:
    if outcome != "redeemed_now":
        code, message = REFUSED[outcome]
        raise HTTPException(code, {"code": outcome, "message": message})
    now = _now()
    made = next(
        (e for e in passes.entitlements(conn, user_id, now) if e.id == pass_id), None
    )
    if made is None:  # Never: it was made just now.
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Try again.")
    return Redeemed(entitlement=_entitlement_out(made))


@router.post("/{voucher_id}/redeem", responses={404: {}, 409: {}, 429: {}})
def redeem_gift(
    voucher_id: UUID, request: Request, user: Viewer, db: AppDatabase
) -> Redeemed:
    """Redeems one of the viewer's gifts: a watch-only pass for its days,
    starting when their other passes end, or now."""
    request.app.state.rate_limiter.check("gift", str(user.user_id), REDEEM_TAP)
    with db.as_user(user.user_id) as conn:
        outcome, pass_id = vouchers.redeem(conn, user.user_id, voucher_id=voucher_id)
        return _redeemed(conn, user.user_id, outcome, pass_id)


@router.post("/redeem", responses={404: {}, 409: {}, 429: {}})
def redeem_code(
    body: RedeemCode, request: Request, user: Viewer, db: AppDatabase
) -> Redeemed:
    """Redeems a gift by the code its email gave. A code works only on the
    account it was given to, and only a few tries an hour are allowed."""
    request.app.state.rate_limiter.check("gift_code", str(user.user_id), REDEEM_CODE)
    with db.as_user(user.user_id) as conn:
        outcome, pass_id = vouchers.redeem(conn, user.user_id, code=body.code)
        return _redeemed(conn, user.user_id, outcome, pass_id)
