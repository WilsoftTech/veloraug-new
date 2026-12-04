"""Passes and their payments: Step 10B, and the six tiers of Milestone 10.
See docs/step-10a-payments-plan.md.

Everything here runs in Database.as_user, so row-level security limits it
to the viewer's own payments and passes. Pesapal's notifications find a
payment's owner with `owner_of`, by the tracking ID alone.

Only `apply_status` turns a payment into a pass, and only on Pesapal's own
status: COMPLETED, for this payment's reference, its exact amount, in UGX.
The database refuses a pass that doesn't match its payment as well.

Each pass is an entitlement of its own: a start, an end, a plan, and the
devices and streams that plan allowed when it was bought. Passes never
overlap: a new one starts when the last one ends, so buying early never
loses time, and two tiers' allowances are never added together. The pass
running now decides the limits.
"""

import logging
import math
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal
from uuid import UUID

import psycopg

from app import audit, pesapal
from app.pesapal import PesapalClient, PesapalError, Status

logger = logging.getLogger("veloraug.passes")

CURRENCY = "UGX"
# A payment not completed within this long is given up on.
GIVE_UP_AFTER = timedelta(hours=24)
# Payments that can still change when Pesapal is asked. A completed one
# can still be reversed, but only a notification checks it again.
OPEN = ("started", "pending", "failed")
# Whatever the plan, an account never has more than this many devices or
# streams. The database enforces it too.
MAX_DEVICES = 3
MAX_STREAMS = 3
# A checkout retried this soon, for the same plan at the same price, reuses
# the payment already sent to Pesapal instead of making another.
REUSE_CHECKOUT_FOR = timedelta(minutes=10)
# How long a checkout may take to get its order from Pesapal. A newer one
# still waiting holds off another for the same plan; an older one's answer
# was lost, and Pesapal's notification may still match it.
STARTING_FOR = timedelta(minutes=2)
# The lock that serializes one viewer's passes.
_PASS_LOCK = 6


class NotForSale(Exception):
    pass


class PlanChangeRefused(Exception):
    pass


class NotRefundable(Exception):
    """Only a completed payment can be marked refunded."""


@dataclass(frozen=True)
class Plan:
    id: str
    days: int
    price_ugx: int | None
    display_name: str
    description: str | None
    max_devices: int
    max_streams: int
    display_order: int
    featured: bool
    for_sale: bool
    legacy: bool


@dataclass(frozen=True)
class Payment:
    id: UUID
    user_id: UUID
    plan_id: str
    days: int
    amount_ugx: int
    state: str
    tracking_id: str | None
    email: str | None
    phone: str | None
    created_at: datetime
    plan_name: str
    max_devices: int
    max_streams: int
    redirect_url: str | None
    confirmation_code: str | None
    completed_at: datetime | None
    reason: str | None


@dataclass(frozen=True)
class Entitlement:
    """One pass: its own start, end, plan and allowances."""

    id: UUID
    # None for a pass an admin granted.
    payment_id: UUID | None
    plan_id: str
    plan_name: str
    starts_at: datetime
    ends_at: datetime
    max_devices: int
    max_streams: int
    # Only a payment's pass allows downloads: migration 0024. Free days are
    # for watching only.
    can_download: bool = True
    # Where it came from: "paid", "free_days" an admin gave, or a "gift"
    # voucher redeemed (0025).
    kind: str = "paid"


@dataclass(frozen=True)
class PassStatus:
    # The pass running now, if any, and when it ends.
    current_ends_at: datetime | None
    # The end of the last pass bought, if any is still to come.
    ends_at: datetime | None


PAYMENT_COLUMNS = (
    "id, user_id, plan_id, days, amount_ugx, state, tracking_id, email, phone, "
    "created_at, plan_name, max_devices, max_streams, redirect_url, "
    "confirmation_code, completed_at, reason"
)
PLAN_COLUMNS = (
    "id, days, price_ugx, display_name, description, max_devices, max_streams, "
    "display_order, featured, for_sale, legacy"
)
# A pass is a payment's or, from migration 0018, an admin's grant: a
# granted pass takes its plan's name.
ENTITLEMENT_COLUMNS = (
    "s.id, s.payment_id, s.plan_id, coalesce(p.plan_name, pp.display_name), "
    "s.starts_at, s.ends_at, s.max_devices, s.max_streams, s.can_download, "
    "case when s.payment_id is not null then 'paid' "
    "when s.grant_id is not null then 'free_days' else 'gift' end"
)


# --- Plans -------------------------------------------------------------------


def plans(conn: psycopg.Connection, *, for_sale_only: bool = True) -> list[Plan]:
    """The plans in their display order. For sale: on sale, with a price,
    and not a legacy pass."""
    rows = conn.execute(
        f"select {PLAN_COLUMNS} from public.pass_plans order by display_order, days"
    ).fetchall()
    found = [Plan(*row) for row in rows]
    if not for_sale_only:
        return found
    return [p for p in found if p.for_sale and p.price_ugx is not None and not p.legacy]


def update_plan(
    conn: psycopg.Connection,
    plan_id: str,
    *,
    price_ugx: int | None = None,
    change_price: bool = False,
    for_sale: bool | None = None,
    featured: bool | None = None,
) -> Plan:
    """An admin's change to one plan. Never touches a payment or a pass:
    what was bought keeps its own snapshot. The database records the
    change in plan_changes."""
    row = conn.execute(
        f"select {PLAN_COLUMNS} from public.pass_plans where id = %s for update",
        (plan_id,),
    ).fetchone()
    if row is None:
        raise LookupError(plan_id)
    plan = Plan(*row)
    price = price_ugx if change_price else plan.price_ugx
    sale = plan.for_sale if for_sale is None else for_sale
    feature = plan.featured if featured is None else featured
    if plan.legacy and sale:
        raise PlanChangeRefused("A legacy pass can't go back on sale.")
    if sale and price is None:
        raise PlanChangeRefused("A plan on sale needs a price.")
    if feature and not sale:
        if featured:
            raise PlanChangeRefused("Only a plan on sale can be featured.")
        feature = False
    if feature and not plan.featured:
        # One featured plan at a time.
        conn.execute(
            "update public.pass_plans set featured = false, updated_at = now() "
            "where featured and id <> %s",
            (plan_id,),
        )
    row = conn.execute(
        f"""
        update public.pass_plans
        set price_ugx = %s, for_sale = %s, featured = %s, updated_at = now()
        where id = %s returning {PLAN_COLUMNS}
        """,
        (price, sale, feature, plan_id),
    ).fetchone()
    return Plan(*row)


def set_price(conn: psycopg.Connection, plan_id: str, price_ugx: int | None) -> Plan:
    """Step 10B's price change. No price also takes the plan off sale."""
    return update_plan(
        conn,
        plan_id,
        price_ugx=price_ugx,
        change_price=True,
        for_sale=False if price_ugx is None else None,
    )


# --- Payments ----------------------------------------------------------------


def start_payment(
    conn: psycopg.Connection,
    user_id: UUID,
    plan_id: str,
    *,
    email: str | None,
    phone: str | None,
) -> Payment:
    plan = next((p for p in plans(conn) if p.id == plan_id), None)
    if plan is None or plan.price_ugx is None:
        raise NotForSale(plan_id)
    # The price, length and allowances are copied from the plan as it is on
    # sale now. The database checks they match, and never lets them change.
    row = conn.execute(
        f"""
        insert into public.payments (user_id, plan_id, days, amount_ugx, email,
          phone, plan_name, max_devices, max_streams)
        values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        returning {PAYMENT_COLUMNS}
        """,
        (
            user_id,
            plan.id,
            plan.days,
            plan.price_ugx,
            email,
            phone,
            plan.display_name,
            plan.max_devices,
            plan.max_streams,
        ),
    ).fetchone()
    return Payment(*row)


class CheckoutStarting(Exception):
    """Another request is asking Pesapal for this checkout's order now."""


class CheckoutEnded(Exception):
    """This attempt is already associated with an ended payment."""


def reserve_checkout(
    conn: psycopg.Connection,
    user_id: UUID,
    plan_id: str,
    now: datetime,
    *,
    email: str | None,
    phone: str | None,
    attempt_id: UUID | None = None,
) -> tuple[Payment, bool]:
    """The payment to send the viewer to, and whether it was made just now,
    VUG-SEC-004. Run in its own transaction: it holds a lock on the viewer's
    checkouts until that commits, so two at once can't both make a payment.
    Pesapal is asked for an order only after this has committed.

    The same attempt, or the same plan at today's price within a few
    minutes, answers the pending payment already made. One still being sent
    to Pesapal raises CheckoutStarting. Raises NotForSale."""
    conn.execute(
        "select pg_advisory_xact_lock(hashtextextended(%s, 0))",
        (f"veloraug.checkout.{user_id}",),
    )
    if attempt_id is not None:
        payment = checkout_attempt(conn, attempt_id)
        if payment is not None:
            if payment.plan_id != plan_id:
                raise CheckoutEnded
            if payment.state == "pending" and payment.redirect_url is not None:
                return payment, False
            if payment.state in ("started", "pending") and (
                payment.created_at > now - GIVE_UP_AFTER
            ):
                raise CheckoutStarting
            raise CheckoutEnded
    again = reusable_checkout(conn, plan_id, now)
    if again is not None:
        bind_checkout_attempt(conn, user_id, attempt_id, again.id)
        return again, False
    starting = conn.execute(
        """
        select 1 from public.payments
        where plan_id = %s and state in ('started', 'pending') and redirect_url is null
          and created_at > %s
        limit 1
        """,
        (plan_id, now - STARTING_FOR),
    ).fetchone()
    if starting is not None:
        raise CheckoutStarting
    payment = start_payment(conn, user_id, plan_id, email=email, phone=phone)
    bind_checkout_attempt(conn, user_id, attempt_id, payment.id)
    return payment, True


def started_by_reference(conn: psycopg.Connection, reference: str) -> Payment | None:
    """The payment whose order Pesapal may have made though its answer was
    lost: still started, with no tracking ID. Run in Database.anonymous: the
    database shows only the payment with this exact ID, VUG-SEC-004."""
    try:
        payment_id = UUID(reference)
    except ValueError:
        return None
    conn.execute(
        "select set_config('app.payment_reference', %s, true)", (str(payment_id),)
    )
    row = conn.execute(
        f"select {PAYMENT_COLUMNS} from public.payments where id = %s",
        (payment_id,),
    ).fetchone()
    conn.execute("select set_config('app.payment_reference', '', true)")
    return Payment(*row) if row else None


def reusable_checkout(
    conn: psycopg.Connection, plan_id: str, now: datetime
) -> Payment | None:
    """The viewer's own pending payment for this plan, at today's price,
    started in the last few minutes: a retried checkout reuses it."""
    plan = next((p for p in plans(conn) if p.id == plan_id), None)
    if plan is None:
        return None
    row = conn.execute(
        f"""
        select {PAYMENT_COLUMNS} from public.payments
        where plan_id = %s and amount_ugx = %s and state = 'pending'
          and redirect_url is not null and created_at > %s
        order by created_at desc limit 1
        """,
        (plan_id, plan.price_ugx, now - REUSE_CHECKOUT_FOR),
    ).fetchone()
    return Payment(*row) if row else None


def checkout_attempt(conn: psycopg.Connection, attempt_id: UUID) -> Payment | None:
    row = conn.execute(
        f"""
        select {PAYMENT_COLUMNS} from public.payments where id = (
          select payment_id from public.checkout_attempts where attempt_id = %s
        )
        """,
        (attempt_id,),
    ).fetchone()
    return Payment(*row) if row else None


def bind_checkout_attempt(
    conn: psycopg.Connection, user_id: UUID, attempt_id: UUID | None, payment_id: UUID
) -> None:
    if attempt_id is not None:
        conn.execute(
            "insert into public.checkout_attempts (user_id, attempt_id, payment_id) "
            "values (%s, %s, %s)",
            (user_id, attempt_id, payment_id),
        )


def sent_to_pesapal(
    conn: psycopg.Connection,
    payment_id: UUID,
    tracking_id: str,
    redirect_url: str | None = None,
):
    conn.execute(
        """
        update public.payments
        set state = case when state = 'started' then 'pending' else state end,
          tracking_id = %s, redirect_url = coalesce(redirect_url, %s),
          updated_at = now()
        where id = %s and (
          (state = 'started' and tracking_id is null)
          or (tracking_id = %s and redirect_url is null and %s::text is not null)
        )
        """,
        (tracking_id, redirect_url, payment_id, tracking_id, redirect_url),
    )


def refused_by_pesapal(conn: psycopg.Connection, payment_id: UUID, reason: str):
    conn.execute(
        """
        update public.payments
        set state = 'abandoned', reason = %s, updated_at = now()
        where id = %s and state = 'started'
        """,
        (reason[:300], payment_id),
    )


def get_payment(conn: psycopg.Connection, payment_id: UUID) -> Payment | None:
    row = conn.execute(
        f"select {PAYMENT_COLUMNS} from public.payments where id = %s",
        (payment_id,),
    ).fetchone()
    return Payment(*row) if row else None


def recent_payments(conn: psycopg.Connection, limit: int = 20) -> list[Payment]:
    """The viewer's own payments, newest first."""
    rows = conn.execute(
        f"""
        select {PAYMENT_COLUMNS} from public.payments
        order by created_at desc limit %s
        """,
        (limit,),
    ).fetchall()
    return [Payment(*row) for row in rows]


def open_payments(conn: psycopg.Connection, now: datetime, limit: int = 3):
    """The viewer's own payments still worth asking Pesapal about."""
    rows = conn.execute(
        f"""
        select {PAYMENT_COLUMNS} from public.payments
        where state = any(%s) and tracking_id is not null and created_at > %s
        order by created_at desc limit %s
        """,
        (list(OPEN), now - GIVE_UP_AFTER, limit),
    ).fetchall()
    return [Payment(*row) for row in rows]


def owner_of(conn: psycopg.Connection, tracking_id: str) -> UUID | None:
    """Whose payment this tracking ID is. Run in Database.anonymous: the
    database shows only the payment with this exact tracking ID."""
    conn.execute("select set_config('app.tracking_id', %s, true)", (tracking_id,))
    row = conn.execute(
        "select user_id from public.payments where tracking_id = %s", (tracking_id,)
    ).fetchone()
    conn.execute("select set_config('app.tracking_id', '', true)")
    return row[0] if row else None


# --- Pesapal's answer --------------------------------------------------------


def _matches(payment: Payment, status: Status) -> str | None:
    """Why a COMPLETED status can't be trusted for this payment, if so."""
    if status.merchant_reference != str(payment.id):
        return "Pesapal's reference isn't this payment's"
    if (status.currency or "").upper() != CURRENCY:
        return "Payment currency did not match"
    if (
        status.amount is None
        or not math.isfinite(status.amount)
        or (abs(status.amount - payment.amount_ugx) > 0.001)
    ):
        return "Payment amount did not match"
    return None


def apply_status(
    conn: psycopg.Connection,
    payment_id: UUID,
    status: Status,
    now: datetime,
    *,
    give_up_after: timedelta = GIVE_UP_AFTER,
    audit_admin_id: UUID | None = None,
) -> str:
    """Records Pesapal's status of one payment, in the viewer's transaction.
    Answers the payment's state afterwards. Seeing the same status again
    changes nothing, so a notification and the app checking together make
    one pass: the payment's row is locked, and a pass is unique per
    payment."""
    row = conn.execute(
        f"select {PAYMENT_COLUMNS} from public.payments where id = %s for update",
        (payment_id,),
    ).fetchone()
    if row is None:
        raise LookupError(payment_id)
    payment = Payment(*row)
    conn.execute(
        "select set_config('app.audit_source', 'provider', true), "
        "set_config('app.audit_admin_id', %s, true)",
        (str(audit_admin_id) if audit_admin_id is not None else "",),
    )
    details = (status.payment_method, status.confirmation_code)

    if payment.state == "refunded":
        # Pesapal still reports a refunded payment completed: an admin's
        # refund is final.
        return payment.state

    if status.code == pesapal.COMPLETED:
        # An abandoned payment that Pesapal says was paid after all, such as
        # after the admins' timeout, is honoured: the money arrived.
        if payment.state in ("completed", "reversed"):
            return payment.state
        if payment.state == "abandoned":
            logger.info("payment %s was paid after it was given up on", payment.id)
        problem = _matches(payment, status)
        if problem:
            logger.warning("payment %s not accepted: %s", payment.id, problem)
            audit.event(
                "payment.rejected", payment_id=payment.id, user_id=payment.user_id
            )
            conn.execute(
                """
                update public.payments set state = 'failed', reason = %s,
                  updated_at = now() where id = %s
                """,
                (f"Not accepted: {problem}"[:300], payment.id),
            )
            return "failed"
        conn.execute(
            """
            update public.payments set state = 'completed', completed_at = %s,
              payment_method = %s, confirmation_code = %s, reason = null,
              updated_at = now()
            where id = %s
            """,
            (now, *details, payment.id),
        )
        made = _make_pass(conn, payment, now)
        logger.info("payment %s completed: a %s pass", payment.id, payment.plan_id)
        audit.event(
            "payment.completed",
            payment_id=payment.id,
            user_id=payment.user_id,
            plan_id=payment.plan_id,
            amount_ugx=payment.amount_ugx,
            pass_starts_at=made.starts_at if made else None,
        )
        return "completed"

    if status.code == pesapal.REVERSED:
        if payment.state == "reversed":
            return "reversed"
        conn.execute(
            "update public.payments set state = 'reversed', updated_at = now() "
            "where id = %s",
            (payment.id,),
        )
        revoked = conn.execute(
            """
            update public.passes set revoked_at = %s
            where payment_id = %s and revoked_at is null
            returning id
            """,
            (now, payment.id),
        ).fetchall()
        if revoked:
            _end_sessions_of_passes(conn, [r[0] for r in revoked], now)
            _reschedule(conn, payment.user_id, now)
        logger.info("payment %s reversed: its pass has ended", payment.id)
        audit.event("payment.reversed", payment_id=payment.id, user_id=payment.user_id)
        return "reversed"

    if payment.state not in OPEN:
        return payment.state
    if now - payment.created_at > give_up_after:
        conn.execute(
            """
            update public.payments set state = 'abandoned', updated_at = now(),
              reason = coalesce(reason, %s)
            where id = %s
            """,
            (f"Not paid within {_duration(give_up_after)}", payment.id),
        )
        audit.event("payment.abandoned", payment_id=payment.id, user_id=payment.user_id)
        return "abandoned"
    if status.code == pesapal.FAILED:
        conn.execute(
            """
            update public.payments set state = 'failed', updated_at = now(),
              payment_method = coalesce(%s, payment_method),
              reason = %s
            where id = %s
            """,
            (status.payment_method, "Pesapal reported the payment failed", payment.id),
        )
        if payment.state != "failed":
            audit.event(
                "payment.failed", payment_id=payment.id, user_id=payment.user_id
            )
        return "failed"
    # INVALID, or anything else: not paid yet.
    return payment.state


def _lock_passes(conn: psycopg.Connection, user_id: UUID) -> None:
    # One viewer's passes are made and moved one transaction at a time, so
    # two completions never both start from the same end.
    conn.execute(
        "select pg_advisory_xact_lock(hashtextextended(%s, %s))",
        (str(user_id), _PASS_LOCK),
    )


def _make_pass(
    conn: psycopg.Connection, payment: Payment, now: datetime
) -> Entitlement | None:
    _lock_passes(conn, payment.user_id)
    (last_end,) = conn.execute(
        """
        select max(ends_at) from public.passes
        where user_id = %s and revoked_at is null and ends_at > %s
        """,
        (payment.user_id, now),
    ).fetchone()
    starts = max(now, last_end) if last_end else now
    row = conn.execute(
        """
        insert into public.passes (user_id, payment_id, starts_at, ends_at,
          plan_id, max_devices, max_streams)
        values (%s, %s, %s, %s::timestamptz + make_interval(days => %s), %s, %s, %s)
        on conflict (payment_id) do nothing
        returning id, starts_at, ends_at
        """,
        (
            payment.user_id,
            payment.id,
            starts,
            starts,
            payment.days,
            payment.plan_id,
            payment.max_devices,
            payment.max_streams,
        ),
    ).fetchone()
    if row is None:
        return None
    return Entitlement(
        id=row[0],
        payment_id=payment.id,
        plan_id=payment.plan_id,
        plan_name=payment.plan_name,
        starts_at=row[1],
        ends_at=row[2],
        max_devices=payment.max_devices,
        max_streams=payment.max_streams,
    )


def _reschedule(conn: psycopg.Connection, user_id: UUID, now: datetime) -> None:
    """After a reversal, the passes still to come move up, in the order they
    were queued, so no paid time is left behind a gap. A pass already
    running never moves."""
    _lock_passes(conn, user_id)
    rows = conn.execute(
        """
        select id, starts_at, ends_at from public.passes
        where user_id = %s and revoked_at is null and ends_at > %s
        order by starts_at, created_at
        """,
        (user_id, now),
    ).fetchall()
    cursor = now
    for pass_id, starts, ends in rows:
        if starts <= now:
            cursor = max(cursor, ends)
            continue
        if starts > cursor:
            length = ends - starts
            conn.execute(
                "update public.passes set starts_at = %s, ends_at = %s where id = %s",
                (cursor, cursor + length, pass_id),
            )
            ends = cursor + length
        cursor = ends


def _end_sessions_of_passes(
    conn: psycopg.Connection, pass_ids: list[UUID], now: datetime
) -> None:
    conn.execute(
        """
        update public.playback_sessions
        set ended_at = %s, end_reason = 'pass_ended'
        where pass_id = any(%s) and ended_at is null
        """,
        (now, pass_ids),
    )


def refund(
    conn: psycopg.Connection, payment_id: UUID, admin_id: UUID, now: datetime
) -> Payment:
    """Marks a completed payment refunded in full, after an admin refunded it
    on Pesapal, which never reports refunds. Its pass ends at once, what it
    was playing stops, and the passes queued behind it move up. Raises
    LookupError for no such payment, NotRefundable unless it's completed."""
    # Not `for update`: the admin role's update policy matches only completed
    # payments, so that would hide any other. The update below takes the
    # lock, and finds nothing if another refund got there first.
    row = conn.execute(
        f"select {PAYMENT_COLUMNS} from public.payments where id = %s",
        (payment_id,),
    ).fetchone()
    if row is None:
        raise LookupError(payment_id)
    payment = Payment(*row)
    row = conn.execute(
        f"""
        update public.payments set state = 'refunded', refunded_at = %s,
          refunded_by = %s, reason = 'Refunded in full', updated_at = now()
        where id = %s and state = 'completed'
        returning {PAYMENT_COLUMNS}
        """,
        (now, admin_id, payment.id),
    ).fetchone()
    if row is None:
        (state,) = conn.execute(
            "select state from public.payments where id = %s", (payment.id,)
        ).fetchone()
        raise NotRefundable(state)
    revoked = conn.execute(
        """
        update public.passes set revoked_at = %s
        where payment_id = %s and revoked_at is null
        returning id
        """,
        (now, payment.id),
    ).fetchall()
    if revoked:
        _end_sessions_of_passes(conn, [r[0] for r in revoked], now)
        _reschedule(conn, payment.user_id, now)
    logger.info("payment %s refunded: its pass has ended", payment.id)
    audit.event(
        "payment.refunded",
        payment_id=payment.id,
        user_id=payment.user_id,
        admin_id=admin_id,
        amount_ugx=payment.amount_ugx,
    )
    return Payment(*row)


class NotRevocable(Exception):
    """A pass already revoked, or already over: 'revoked' or 'over'."""


# What a pass came from, for the admin's words and the audit log.
PassSource = Literal["paid", "free_days", "gift"]


def revoke(
    conn: psycopg.Connection,
    user_id: UUID,
    pass_id: UUID,
    admin_id: UUID,
    now: datetime,
) -> PassSource:
    """An admin ends one of an account's passes now, running or still to
    come: a payment's, free days or a redeemed gift. Everything it gave is
    reset with it: what it was playing stops, its downloads' places are
    freed (pending or done), and the passes queued behind it move up, so no
    gap is left. A payment stays as it was: refunding is its own step.
    Raises LookupError for no such pass of the account, NotRevocable if
    it's revoked or over already."""
    _lock_passes(conn, user_id)
    row = conn.execute(
        """
        select payment_id, grant_id, revoked_at, ends_at from public.passes
        where id = %s and user_id = %s
        """,
        (pass_id, user_id),
    ).fetchone()
    if row is None:
        raise LookupError(pass_id)
    payment_id, grant_id, revoked_at, ends_at = row
    if revoked_at is not None:
        raise NotRevocable("revoked")
    if ends_at <= now:
        raise NotRevocable("over")
    conn.execute(
        "update public.passes set revoked_at = %s where id = %s", (now, pass_id)
    )
    _end_sessions_of_passes(conn, [pass_id], now)
    (freed,) = conn.execute(
        """
        with freed as (
          update public.download_claims
          set state = 'reset', reset_at = %s, reset_by = %s
          where pass_id = %s and state in ('pending', 'completed')
          returning 1
        )
        select count(*) from freed
        """,
        (now, admin_id, pass_id),
    ).fetchone()
    _reschedule(conn, user_id, now)
    source: PassSource = "paid" if payment_id else "free_days" if grant_id else "gift"
    logger.info("admin %s revoked pass %s (%s)", admin_id, pass_id, source)
    audit.event(
        "admin.pass_revoked",
        admin_id=admin_id,
        user_id=user_id,
        pass_id=pass_id,
        reason=source,
        count=freed,
    )
    return source


# --- Asking Pesapal ----------------------------------------------------------


def _duration(span: timedelta) -> str:
    """'24 hours', '90 minutes'."""
    minutes = int(span.total_seconds() // 60)
    if minutes % 60 == 0:
        hours = minutes // 60
        return f"{hours} hour" + ("" if hours == 1 else "s")
    return f"{minutes} minutes"


def refresh(
    db,
    client: PesapalClient,
    user_id: UUID,
    payment: Payment,
    now: datetime,
    *,
    even_if_completed: bool = False,
    give_up_after: timedelta = GIVE_UP_AFTER,
) -> str:
    """Asks Pesapal about one of the viewer's payments, outside any
    transaction, then records the answer. Answers the state afterwards.
    Raises PesapalUnavailable when Pesapal can't be asked."""
    # A notification means Pesapal's status changed: even a completed
    # payment may be reversed, and an abandoned one paid after all.
    settled = ("reversed", "refunded") + (
        () if even_if_completed else ("completed", "abandoned")
    )
    if payment.state in settled or payment.tracking_id is None:
        return payment.state
    try:
        status = client.status(payment.tracking_id)
    except pesapal.PesapalUnavailable:
        raise
    except PesapalError as error:
        # Pesapal may refuse to report a payment nobody has paid yet.
        logger.info(
            "payment %s not reported yet (%s)", payment.id, type(error).__name__
        )
        status = Status(None, "", None, None, None, None, None)
    with db.as_user(user_id) as conn:
        return apply_status(conn, payment.id, status, now, give_up_after=give_up_after)


# Pesapal's answer when it can't be asked, or has nothing to say.
NO_ANSWER = Status(None, "", None, None, None, None, None)


@dataclass(frozen=True)
class Settled:
    """What settling stale payments did."""

    checked: int
    # Payment ID -> its state now.
    states: dict[UUID, str]
    # Pesapal couldn't be asked, so some were left for next time.
    pesapal_down: bool = False


def stale_payments(
    conn: psycopg.Connection, now: datetime, after: timedelta, limit: int
) -> list[tuple[UUID, UUID, str | None]]:
    """(payment, owner, tracking ID) of payments still started or pending
    after `after`, oldest first. Any role that can read payments."""
    return conn.execute(
        """
        select id, user_id, tracking_id from public.payments
        where state in ('started', 'pending') and created_at < %s
        order by created_at limit %s
        """,
        (now - after, limit),
    ).fetchall()


def settle_stale(
    db,
    client: PesapalClient | None,
    stale: list[tuple[UUID, UUID, str | None]],
    now: datetime,
    after: timedelta,
    *,
    audit_admin_id: UUID | None = None,
) -> Settled:
    """Settles payments left started or pending past `after`: those sent to
    Pesapal are asked about first, so one paid after all is completed and
    gets its pass; the rest are given up on. One never sent to Pesapal, or
    with Pesapal not set up, is given up on at once. When Pesapal can't be
    asked, those sent to it are left for next time rather than guessed."""
    states: dict[UUID, str] = {}
    down = False
    for payment_id, user_id, tracking_id in stale:
        status = NO_ANSWER
        if tracking_id is not None and client is not None and not down:
            try:
                status = client.status(tracking_id)
            except pesapal.PesapalUnavailable:
                down = True
                continue
            except PesapalError as error:
                logger.info(
                    "payment %s not reported (%s)", payment_id, type(error).__name__
                )
        elif tracking_id is not None and client is not None:
            continue
        with db.as_user(user_id) as conn:
            states[payment_id] = apply_status(
                conn,
                payment_id,
                status,
                now,
                give_up_after=after,
                audit_admin_id=audit_admin_id,
            )
    return Settled(checked=len(states), states=states, pesapal_down=down)


# --- Who may watch -----------------------------------------------------------


def entitlements(
    conn: psycopg.Connection, user_id: UUID, now: datetime
) -> list[Entitlement]:
    """The viewer's passes running now or still to come, in order."""
    rows = conn.execute(
        f"""
        select {ENTITLEMENT_COLUMNS}
        from public.passes s left join public.payments p on p.id = s.payment_id
        left join public.pass_plans pp on pp.id = s.plan_id
        where s.user_id = %s and s.revoked_at is null and s.ends_at > %s
        order by s.starts_at
        """,
        (user_id, now),
    ).fetchall()
    return [Entitlement(*row) for row in rows]


def current_entitlement(
    conn: psycopg.Connection, user_id: UUID, now: datetime
) -> Entitlement | None:
    """The pass running now, which decides the device and stream limits."""
    return next(
        (e for e in entitlements(conn, user_id, now) if e.starts_at <= now), None
    )


def history(conn: psycopg.Connection, user_id: UUID, limit: int = 20):
    """Every pass the viewer has had, newest first, with whether it was
    revoked."""
    rows = conn.execute(
        f"""
        select {ENTITLEMENT_COLUMNS}, s.revoked_at
        from public.passes s left join public.payments p on p.id = s.payment_id
        left join public.pass_plans pp on pp.id = s.plan_id
        where s.user_id = %s order by s.starts_at desc limit %s
        """,
        (user_id, limit),
    ).fetchall()
    return [(Entitlement(*row[:10]), row[10]) for row in rows]


def pass_status(conn: psycopg.Connection, user_id: UUID, now: datetime) -> PassStatus:
    found = entitlements(conn, user_id, now)
    current = next((e.ends_at for e in found if e.starts_at <= now), None)
    return PassStatus(
        current_ends_at=current,
        ends_at=max(e.ends_at for e in found) if found and current else None,
    )


def is_admin(conn: psycopg.Connection, user_id: UUID) -> bool:
    """Under the API's role the database shows only the viewer's own row."""
    return (
        conn.execute(
            "select 1 from public.admins where user_id = %s", (user_id,)
        ).fetchone()
        is not None
    )
