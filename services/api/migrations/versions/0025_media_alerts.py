"""Media alerts: which storage alerts are firing, and when the owner was told.

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-29

Additive only. app/media_alerts.py keeps one row per alert key, so a restart
never resends an alert, reminders follow repeat_hours, and a "cleared" email
goes once. Holds keys, severities and one-line summaries (counts, sizes,
ages): never a credential or who uploaded what.
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

MEDIA_ROLE = "veloraug_media"
EDITOR_ROLE = "veloraug_editor"

UPGRADE = [
    """
    create table public.media_alerts (
      key text primary key check (key ~ '^[a-z][a-z_]{0,39}$'),
      source text not null check (source in ('worker', 'watchdog')),
      severity text not null check (severity in ('warning', 'critical')),
      firing boolean not null,
      summary text not null check (char_length(summary) <= 300),
      first_seen_at timestamptz not null,
      last_change_at timestamptz not null,
      last_notified_at timestamptz
    )
    """,
    "alter table public.media_alerts enable row level security",
    "alter table public.media_alerts force row level security",
    f"""
    revoke all on table public.media_alerts
      from public, veloraug_app, {EDITOR_ROLE}, {MEDIA_ROLE}
    """,
    f"grant select, insert, update on table public.media_alerts to {MEDIA_ROLE}",
    f"grant select on table public.media_alerts to {EDITOR_ROLE}",
    f"""
    create policy media_alerts_media on public.media_alerts
      for all to {MEDIA_ROLE} using (true) with check (true)
    """,
    f"""
    create policy media_alerts_editor on public.media_alerts
      for select to {EDITOR_ROLE} using (true)
    """,
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = ["drop table public.media_alerts"]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
