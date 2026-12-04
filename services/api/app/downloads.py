"""Downloads on paid passes: one per device, per title, per pass. See
migration 0026.

A download asked for on a paid pass takes a place for its item: a claim,
pending until the media gateway says the file was sent through, then
completed. A pass has as many places for each item as it has devices, and
one device takes at most one. A pending claim not completed by its grant's
end lapses, and its place is free again, so a failed download can be tried
again. Asking again on the same device while a claim is pending answers the
same claim, so a download can be restarted.

The database checks every new claim under the viewer's pass lock, so two
devices at once can't both take the last place.
"""

import logging
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import psycopg

from app import audit
from app.devices import Device
from app.passes import Entitlement

logger = logging.getLogger("veloraug.downloads")


@dataclass(frozen=True)
class Allowance:
    # Places taken for the item on this pass, this one included.
    used: int
    # Places the pass has for each item: its devices.
    limit: int


class DownloadRefused(Exception):
    def __init__(self, code: str, message: str, allowance: Allowance) -> None:
        super().__init__(message)
        self.code = code
        self.allowance = allowance


USED_ON_DEVICE = (
    "You've already downloaded this on this device with this plan. "
    "Renew or change plan to download it again."
)
SLOTS_FULL = (
    "This has been downloaded on all {limit} devices your plan allows. "
    "Renew or change plan to download it again."
)


@dataclass(frozen=True)
class Claim:
    id: UUID
    expires_at: datetime
    allowance: Allowance


def _allowance(conn, entitlement: Entitlement, item_id: UUID) -> Allowance:
    (used,) = conn.execute(
        """
        select count(*) from public.download_claims
        where pass_id = %s and item_id = %s
          and (state = 'completed' or (state = 'pending' and expires_at > now()))
        """,
        (entitlement.id, item_id),
    ).fetchone()
    return Allowance(used=used, limit=entitlement.max_devices)


def claim(
    conn: psycopg.Connection,
    *,
    user_id: UUID,
    entitlement: Entitlement,
    device: Device,
    item_id: UUID,
    title: str,
    until: datetime,
) -> Claim:
    """A place for this device to download this item on this pass, until
    `until`: the one it has pending, or a new one. Raises DownloadRefused
    when the device has downloaded it already on this pass, or every place
    is taken."""
    conn.execute(
        """
        update public.download_claims set state = 'expired'
        where user_id = %s and state = 'pending' and expires_at <= now()
        """,
        (user_id,),
    )
    row = conn.execute(
        """
        select id, state, expires_at from public.download_claims
        where pass_id = %s and device_id = %s and item_id = %s
          and state in ('pending', 'completed')
        order by created_at desc limit 1
        """,
        (entitlement.id, device.id, item_id),
    ).fetchone()
    if row is not None and row[1] == "completed":
        raise DownloadRefused(
            "download_used_on_device",
            USED_ON_DEVICE,
            _allowance(conn, entitlement, item_id),
        )
    if row is not None:
        return Claim(row[0], row[2], _allowance(conn, entitlement, item_id))
    try:
        with conn.transaction():
            made = conn.execute(
                """
                insert into public.download_claims (user_id, pass_id, device_id,
                  item_id, title, expires_at)
                values (%s, %s, %s, %s, %s, %s)
                returning id, expires_at
                """,
                (user_id, entitlement.id, device.id, item_id, title[:120], until),
            ).fetchone()
    except psycopg.errors.UniqueViolation:
        # Another request on this device took it a moment ago.
        raise DownloadRefused(
            "download_used_on_device",
            USED_ON_DEVICE,
            _allowance(conn, entitlement, item_id),
        ) from None
    except psycopg.errors.CheckViolation:
        allowance = _allowance(conn, entitlement, item_id)
        raise DownloadRefused(
            "download_slots_full", SLOTS_FULL.format(limit=allowance.limit), allowance
        ) from None
    audit.event(
        "download.claimed", user_id=user_id, device_id=device.id, item_id=item_id
    )
    return Claim(made[0], made[1], _allowance(conn, entitlement, item_id))


def gateway_status(
    conn: psycopg.Connection, claim_id: UUID
) -> tuple[bool, datetime | None]:
    """For the media gateway: may this claim's grant still fetch its file."""
    row = conn.execute(
        "select open, until from public.download_claim_status(%s)", (claim_id,)
    ).fetchone()
    if row is None:
        return False, None
    return bool(row[0]), row[1]


def complete(conn: psycopg.Connection, claim_id: UUID) -> bool:
    """The gateway sent the file through: the claim's place is used."""
    (done,) = conn.execute(
        "select public.complete_download(%s)", (claim_id,)
    ).fetchone()
    if done:
        audit.event("download.completed")
    return bool(done)


# --- Admins ------------------------------------------------------------------


def reset(conn: psycopg.Connection, user_id: UUID, claim_id: UUID, admin_id: UUID):
    """Frees a claim's place, for a support case. False if there's none such
    pending or completed."""
    row = conn.execute(
        """
        update public.download_claims
        set state = 'reset', reset_at = now(), reset_by = %s
        where id = %s and user_id = %s and state in ('pending', 'completed')
        returning id
        """,
        (admin_id, claim_id, user_id),
    ).fetchone()
    if row:
        audit.event("admin.download_reset", admin_id=admin_id, user_id=user_id, count=1)
    return row is not None


def reset_device(
    conn: psycopg.Connection, user_id: UUID, device_id: UUID, admin_id: UUID
) -> int:
    """Frees every place a removed device held, pending or done, on any of
    the account's passes: a device an admin removes leaves nothing behind.
    How many it freed."""
    (freed,) = conn.execute(
        """
        with freed as (
          update public.download_claims
          set state = 'reset', reset_at = now(), reset_by = %s
          where user_id = %s and device_id = %s
            and state in ('pending', 'completed')
          returning 1
        )
        select count(*) from freed
        """,
        (admin_id, user_id, device_id),
    ).fetchone()
    if freed:
        audit.event(
            "admin.download_reset", admin_id=admin_id, user_id=user_id, count=freed
        )
    return freed
