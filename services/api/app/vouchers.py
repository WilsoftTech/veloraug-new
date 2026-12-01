"""Gift vouchers: days an admin gives one account, emailed, redeemed once.
See migration 0025.

A voucher's code is 12 characters from an alphabet without look-alikes
(no 0, O, 1 or I): about 60 bits, shown as XXXX-XXXX-XXXX. Only its SHA-256
is stored. Each email is sent with a new code, so a resend makes the last
one useless. A code only works for the account it was given to.

Redeeming makes a watch-only pass for the voucher's days, queued after the
account's other passes, as free days are. The database does it in one
transaction, so a voucher is redeemed once however many try at once.
"""

import hashlib
import html
import logging
import re
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

import psycopg

from app import app_settings, audit
from app.db import Database
from app.mailer import Mailer, MailError

logger = logging.getLogger("veloraug.vouchers")

ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
CODE_LENGTH = 12
# Emails tried at most this often, this many times, before an admin resends.
RETRY_AFTER = timedelta(minutes=10)
MOST_ATTEMPTS = 5
RETRY_BATCH = 5
# Dates in emails are Uganda's.
ZONE = ZoneInfo("Africa/Kampala")

# Why a voucher couldn't be redeemed, as redeem_voucher answers.
REFUSALS = ("not_found", "redeemed", "expired", "revoked")


def new_code() -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))


def shown(code: str) -> str:
    """As the email shows it: XXXX-XXXX-XXXX."""
    return "-".join(code[i : i + 4] for i in range(0, len(code), 4))


def normal(code: str) -> str | None:
    """The code as typed, without spaces or dashes, in capitals; or None if
    it can't be one."""
    text = re.sub(r"[\s-]", "", code).upper()
    if len(text) != CODE_LENGTH or any(c not in ALPHABET for c in text):
        return None
    return text


def code_hash(code: str) -> bytes:
    return hashlib.sha256(code.encode("ascii")).digest()


# --- Admins ------------------------------------------------------------------


@dataclass(frozen=True)
class Made:
    voucher_id: UUID
    recipient: UUID


def create(
    conn: psycopg.Connection,
    *,
    admin_id: UUID,
    recipients: list[UUID],
    plan_id: str,
    days: int,
    redeem_by: datetime,
    note: str | None,
    max_devices: int | None,
    max_streams: int | None,
) -> list[Made]:
    """One voucher for each account. Its limits are the free-days settings
    unless others are given. Each is made with a code no one is told: its
    email is sent with a new one."""
    values = app_settings.read(conn)
    devices = max_devices or values["free_days_max_devices"]
    streams = max_streams or values["free_days_max_streams"]
    made = []
    for recipient in recipients:
        (voucher_id,) = conn.execute(
            """
            insert into public.vouchers (recipient, plan_id, days, max_devices,
              max_streams, note, redeem_by, code_hash, created_by)
            values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            returning id
            """,
            (
                recipient,
                plan_id,
                days,
                devices,
                streams,
                note,
                redeem_by,
                code_hash(new_code()),
                admin_id,
            ),
        ).fetchone()
        made.append(Made(voucher_id, recipient))
        audit.event(
            "admin.voucher_created",
            admin_id=admin_id,
            user_id=recipient,
            voucher_id=voucher_id,
            count=days,
        )
    return made


def revoke(conn: psycopg.Connection, voucher_id: UUID, admin_id: UUID) -> bool:
    """Revokes a voucher not yet redeemed. False if there's none such."""
    row = conn.execute(
        """
        update public.vouchers set revoked_at = now(), revoked_by = %s
        where id = %s and redeemed_at is null and revoked_at is null
        returning id
        """,
        (admin_id, voucher_id),
    ).fetchone()
    if row:
        audit.event("admin.voucher_revoked", admin_id=admin_id, voucher_id=voucher_id)
    return row is not None


# --- Emails ------------------------------------------------------------------


@dataclass(frozen=True)
class Letter:
    subject: str
    text: str
    html: str


def letter(
    *,
    code: str,
    days: int,
    plan_name: str,
    redeem_by: datetime,
    note: str | None,
    app_url: str,
) -> Letter:
    """The email: plain text and HTML, with the code and a button."""
    day_word = "day" if days == 1 else "days"
    by = redeem_by.astimezone(ZONE).strftime("%d %B %Y").lstrip("0")
    link = f"{app_url}/?gift={code}"
    subject = f"A gift for you: {days} {day_word} of VeloraUG"
    lines = [
        f"You've been given {days} {day_word} of VeloraUG ({plan_name}) "
        "to watch Luganda movies and series.",
        "",
    ]
    if note:
        lines += [f"A note from VeloraUG: {note}", ""]
    lines += [
        f"Redeem it by {by}:",
        f"- open {link}",
        "- or in the app go to Account, Plans & membership, Gifts, and tap Redeem,",
        f"- or enter this code there: {shown(code)}",
        "",
        "The days start when you redeem, after any plan you already have. "
        "They are for watching only, not downloading.",
        "",
        "The code works only on your own VeloraUG account. "
        "If you weren't expecting this, you can ignore this email.",
    ]

    def para(text: str, style: str = _P) -> str:
        return f'<p style="{style}">{text}</p>'

    parts = [
        f'<h1 style="{_H1}">A gift for you</h1>',
        para(
            f"You've been given <strong>{days} {day_word}</strong> of VeloraUG "
            f"({html.escape(plan_name)}) to watch Luganda movies and series."
        ),
        para(f"A note from VeloraUG: {html.escape(note)}") if note else "",
        para(
            f'<a href="{html.escape(link, quote=True)}" style="{_BUTTON}">'
            "Redeem your gift</a>",
            _P_WIDE,
        ),
        para(
            "Or enter this code in the app, under Account, "
            "Plans &amp; membership, Gifts:",
            _P_TIGHT,
        ),
        para(f"<strong>{shown(code)}</strong>", _CODE),
        para(
            f"Redeem it by <strong>{html.escape(by)}</strong>. The days start "
            "when you redeem, after any plan you already have. They are for "
            "watching only, not downloading."
        ),
        para(
            "The code works only on your own VeloraUG account. If you weren't "
            "expecting this, you can ignore this email.",
            _SMALL,
        ),
    ]
    body = (
        f'<!doctype html><html><body style="{_BODY}"><div style="{_CARD}">'
        + "\n".join(p for p in parts if p)
        + "</div></body></html>"
    )
    return Letter(subject=subject, text="\n".join(lines), html=body)


# The email's styles, inline as email needs.
_BODY = (
    "margin:0;padding:24px;background:#0f1115;"
    "font-family:Arial,sans-serif;color:#f2f2f2"
)
_CARD = (
    "max-width:480px;margin:0 auto;background:#1a1d24;border-radius:12px;padding:24px"
)
_H1 = "font-size:20px;margin:0 0 16px"
_P = "margin:0 0 16px"
_P_WIDE = "margin:0 0 24px"
_P_TIGHT = "margin:0 0 8px"
_CODE = "margin:0 0 16px;font-size:22px;letter-spacing:2px;font-family:monospace"
_SMALL = "margin:0;color:#9aa0a6;font-size:13px"
_BUTTON = (
    "display:inline-block;background:#e50914;color:#fff;text-decoration:none;"
    "padding:12px 20px;border-radius:8px;font-weight:bold"
)


def send_email(
    editor_db: Database,
    admin_id: UUID,
    voucher_id: UUID,
    mailer: Mailer,
    app_url: str,
    *,
    resend: bool = False,
) -> bool:
    """Emails a voucher with a new code. A voucher already being sent, or
    redeemed, revoked or past its date, isn't; nor one sent already unless
    an admin resends it. Answers whether it was sent."""
    code = new_code()
    with editor_db.as_user(admin_id) as conn:
        claimed = conn.execute(
            """
            update public.vouchers v
            set email_state = 'sending', email_tried_at = now(),
              email_attempts = email_attempts + 1, code_hash = %(hash)s
            from public.pass_plans pp
            where v.id = %(id)s and pp.id = v.plan_id
              and v.redeemed_at is null and v.revoked_at is null
              and v.redeem_by > now()
              and (v.email_state in ('pending', 'failed')
                or (v.email_state = 'sending' and v.email_tried_at < %(stale)s)
                or (%(resend)s and v.email_state = 'sent'))
            returning v.recipient, v.days, pp.display_name, v.redeem_by, v.note,
              v.email_attempts
            """,
            {
                "id": voucher_id,
                "hash": code_hash(code),
                "stale": datetime.now(UTC) - RETRY_AFTER,
                "resend": resend,
            },
        ).fetchone()
        if claimed is None:
            return False
        recipient, days, plan_name, redeem_by, note, attempt = claimed
        account = conn.execute(
            "select email from public.account_by_id(%s)", (recipient,)
        ).fetchone()
    sent = False
    if account and account[0]:
        email = letter(
            code=code,
            days=days,
            plan_name=plan_name,
            redeem_by=redeem_by,
            note=note,
            app_url=app_url,
        )
        try:
            mailer.send(
                to=account[0],
                subject=email.subject,
                text=email.text,
                html=email.html,
                idempotency_key=f"voucher-{voucher_id}-{attempt}",
            )
            sent = True
        except MailError as error:
            # The reason only: never the address or the code.
            logger.warning("Voucher %s's email failed: %s", voucher_id, error)
    else:
        logger.warning("Voucher %s's account has no email", voucher_id)
    with editor_db.as_user(admin_id) as conn:
        conn.execute(
            """
            update public.vouchers set email_state = %s,
              email_sent_at = case when %s then now() else email_sent_at end
            where id = %s
            """,
            ("sent" if sent else "failed", sent, voucher_id),
        )
    if sent:
        audit.event("voucher.emailed", admin_id=admin_id, voucher_id=voucher_id)
    return sent


def retry_emails(
    editor_db: Database, admin_id: UUID, mailer: Mailer, app_url: str
) -> int:
    """Tries again, a few at a time, the emails not yet sent: as an admin
    looks at the vouchers. Answers how many were sent."""
    with editor_db.as_user(admin_id) as conn:
        due = [
            row[0]
            for row in conn.execute(
                """
                select id from public.vouchers
                where redeemed_at is null and revoked_at is null
                  and redeem_by > now() and email_attempts < %s
                  and (email_state = 'pending'
                    or (email_state in ('failed', 'sending')
                      and email_tried_at < %s))
                order by created_at limit %s
                """,
                (
                    MOST_ATTEMPTS,
                    datetime.now(UTC) - RETRY_AFTER,
                    RETRY_BATCH,
                ),
            )
        ]
    return sum(send_email(editor_db, admin_id, v, mailer, app_url) for v in due)


# --- Viewers -----------------------------------------------------------------


@dataclass(frozen=True)
class Gift:
    id: UUID
    plan_name: str
    days: int
    max_devices: int
    max_streams: int
    note: str | None
    redeem_by: datetime
    created_at: datetime
    # available, redeemed, expired or revoked.
    state: str
    redeemed_at: datetime | None


def gifts(conn: psycopg.Connection, user_id: UUID, now: datetime) -> list[Gift]:
    """The viewer's vouchers, newest first."""
    rows = conn.execute(
        """
        select v.id, pp.display_name, v.days, v.max_devices, v.max_streams,
          v.note, v.redeem_by, v.created_at,
          case when v.redeemed_at is not null then 'redeemed'
               when v.revoked_at is not null then 'revoked'
               when v.redeem_by <= %(now)s then 'expired'
               else 'available' end,
          v.redeemed_at
        from public.vouchers v join public.pass_plans pp on pp.id = v.plan_id
        where v.recipient = %(user)s
        order by v.created_at desc limit 50
        """,
        {"user": user_id, "now": now},
    ).fetchall()
    return [Gift(*row) for row in rows]


def redeem(
    conn: psycopg.Connection,
    user_id: UUID,
    *,
    voucher_id: UUID | None = None,
    code: str | None = None,
) -> tuple[str, UUID | None]:
    """Redeems one of the viewer's vouchers, by its ID or its code. Answers
    ("redeemed_now", the new pass) or a refusal from REFUSALS, with the pass
    a voucher already redeemed made."""
    given = None
    if code is not None:
        text = normal(code)
        if text is None:
            return "not_found", None
        given = code_hash(text)
    outcome, pass_id = conn.execute(
        "select * from public.redeem_voucher(%s, %s)", (voucher_id, given)
    ).fetchone()
    if outcome == "redeemed_now":
        audit.event("voucher.redeemed", user_id=user_id, pass_id=pass_id)
    return outcome, pass_id
