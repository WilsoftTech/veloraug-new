"""Media cleanup: a durable record of every cleanup action.

Revision ID: 0024
Revises: 0023
Create Date: 2026-11-29

Additive only. app/media_cleanup.py writes a row 'pending' before it touches
a file and sets it 'done', 'skipped' or 'failed' after, so a run that is
interrupted leaves a trail, and the next run, which re-checks everything,
marks those 'interrupted'. The history is what admins inspect.

Holds folder and entry names (original IDs or a file name), categories,
sizes and outcomes: never a path outside the media folders, or credentials.
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

MEDIA_ROLE = "veloraug_media"
EDITOR_ROLE = "veloraug_editor"

UPGRADE = [
    """
    create table public.media_cleanup_actions (
      id bigint generated always as identity primary key,
      run_id uuid not null,
      created_at timestamptz not null default clock_timestamp(),
      finished_at timestamptz,
      folder text not null check (folder in ('uploads', 'output', 'quarantine')),
      name text not null check (char_length(name) between 1 and 255),
      original_id uuid,
      category text not null check (category ~ '^[a-z][a-z_]{0,39}$'),
      action text not null check (action in ('delete', 'expire', 'quarantine')),
      bytes bigint not null default 0 check (bytes >= 0),
      status text not null default 'pending'
        check (status in ('pending', 'done', 'skipped', 'failed', 'interrupted')),
      detail text check (char_length(detail) <= 300),
      operator text not null check (char_length(operator) between 1 and 100)
    )
    """,
    """
    create index media_cleanup_actions_recent_idx
      on public.media_cleanup_actions (created_at desc)
    """,
    "alter table public.media_cleanup_actions enable row level security",
    "alter table public.media_cleanup_actions force row level security",
    f"""
    revoke all on table public.media_cleanup_actions
      from public, veloraug_app, {EDITOR_ROLE}, {MEDIA_ROLE}
    """,
    f"grant select, insert on table public.media_cleanup_actions to {MEDIA_ROLE}",
    f"""
    grant update (finished_at, status, detail, bytes)
      on table public.media_cleanup_actions to {MEDIA_ROLE}
    """,
    f"grant select on table public.media_cleanup_actions to {EDITOR_ROLE}",
    f"""
    create policy media_cleanup_actions_media on public.media_cleanup_actions
      for all to {MEDIA_ROLE} using (true) with check (true)
    """,
    f"""
    create policy media_cleanup_actions_editor on public.media_cleanup_actions
      for select to {EDITOR_ROLE} using (true)
    """,
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = ["drop table public.media_cleanup_actions"]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
