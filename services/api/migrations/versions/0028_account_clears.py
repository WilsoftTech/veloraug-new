"""When a viewer last cleared their notifications and their download history.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-03

Notifications aren't stored: they are built from payments, passes, gifts and
devices (0009). Download history is the viewer's download claims (0026),
which count towards each plan's allowance and are kept for support. Neither
can be deleted, so clearing them keeps the time instead, and anything from
before it is left out of the viewer's lists. Nothing is lost to admins or to
the allowance.

Watch history needs nothing new: the viewer's rows are deleted.
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

APP_ROLE = "veloraug_app"
OWN = "user_id = public.current_app_user_id()"

UPGRADE = [
    """
    create table public.account_clears (
      user_id uuid primary key,
      -- Notifications from this time or before aren't shown.
      notifications_before timestamptz,
      -- Downloads finished at this time or before aren't shown.
      downloads_before timestamptz
    )
    """,
    "alter table public.account_clears enable row level security",
    "alter table public.account_clears force row level security",
    "revoke all on table public.account_clears from public",
    f"grant select, insert, delete on table public.account_clears to {APP_ROLE}",
    f"grant update (notifications_before, downloads_before) "
    f"on table public.account_clears to {APP_ROLE}",
    f"create policy account_clears_app_own on public.account_clears for all "
    f"to {APP_ROLE} using ({OWN}) with check ({OWN})",
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "drop table public.account_clears",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
