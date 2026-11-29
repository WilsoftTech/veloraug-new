"""Disk-aware upload admission: the worker's capacity snapshot and a pause.

Revision ID: 0023
Revises: 0022
Create Date: 2026-11-29

Additive only. See docs/architecture/STORAGE_ARCHITECTURE.md.

- media_capacity: one row, written every minute by the media worker, the
  only service that can see the media disk. The upload hooks read it to
  decide whether a new upload fits. It holds sizes and counts only.
- media_admission: one row, the manual pause for new uploads, with why,
  when and by whom. Uploads already started are never stopped by it.

The hooks take a transaction-scoped advisory lock before reading these and
inserting the new upload's row, so two uploads starting at the same moment
can't both be admitted into the same free space.
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

MEDIA_ROLE = "veloraug_media"
EDITOR_ROLE = "veloraug_editor"

UPGRADE = [
    """
    create table public.media_capacity (
      id smallint primary key default 1 check (id = 1),
      sampled_at timestamptz not null,
      free_bytes bigint not null check (free_bytes >= 0),
      total_bytes bigint not null check (total_bytes > 0),
      active_uploads integer not null default 0 check (active_uploads >= 0),
      active_owed_bytes bigint not null default 0 check (active_owed_bytes >= 0),
      stale_uploads integer not null default 0 check (stale_uploads >= 0),
      stale_owed_bytes bigint not null default 0 check (stale_owed_bytes >= 0),
      worker_id text check (char_length(worker_id) <= 100)
    )
    """,
    """
    create table public.media_admission (
      id smallint primary key default 1 check (id = 1),
      paused boolean not null default false,
      reason text check (char_length(reason) <= 200),
      changed_at timestamptz not null default now(),
      changed_by text check (char_length(changed_by) <= 100)
    )
    """,
    "insert into public.media_admission (id) values (1)",
    "alter table public.media_capacity enable row level security",
    "alter table public.media_capacity force row level security",
    "alter table public.media_admission enable row level security",
    "alter table public.media_admission force row level security",
    f"""
    revoke all on table public.media_capacity, public.media_admission
      from public, veloraug_app, {EDITOR_ROLE}, {MEDIA_ROLE}
    """,
    f"grant select, insert, update on table public.media_capacity to {MEDIA_ROLE}",
    f"""
    grant select, update (paused, reason, changed_at, changed_by)
      on table public.media_admission to {MEDIA_ROLE}, {EDITOR_ROLE}
    """,
    f"grant select on table public.media_capacity to {EDITOR_ROLE}",
    f"""
    create policy media_capacity_media on public.media_capacity
      for all to {MEDIA_ROLE} using (true) with check (true)
    """,
    f"""
    create policy media_capacity_editor on public.media_capacity
      for select to {EDITOR_ROLE} using (true)
    """,
    f"""
    create policy media_admission_staff on public.media_admission
      for all to {MEDIA_ROLE}, {EDITOR_ROLE} using (true) with check (true)
    """,
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "drop table public.media_admission",
    "drop table public.media_capacity",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
