"""Media lifecycle: leases, persisted retries, failure codes and history.

Revision ID: 0022
Revises: 0021
Create Date: 2026-11-29

Additive only, so the worker before this keeps working: every new column is
nullable or has a default, and no state is added or renamed. See
docs/architecture/MEDIA_LIFECYCLE.md.

- attempts, next_attempt_at: failures in the current stage, and when the
  original may be tried again. Before this they lived in the worker's memory
  and a restart lost them.
- failure_code: why it failed or waits, as a stable name. reason keeps the
  sentence the owner reads.
- lease_owner, lease_expires_at: which worker holds it, until when. Only an
  expired lease is recovered, so two workers can't take the same original.
- local_cleaned_at: when a published original's local files were deleted.
  Unset on a ready original means a crash came between the two.
- media_original_events: every state change, written by a trigger, so it
  can't be skipped. No foreign key: the history outlives purged rows.
"""

from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

MEDIA_ROLE = "veloraug_media"

UPGRADE = [
    """
    alter table public.media_originals
      add column attempts smallint not null default 0
        check (attempts between 0 and 1000),
      add column next_attempt_at timestamptz,
      add column failure_code text check (failure_code ~ '^[a-z][a-z_]{0,39}$'),
      add column lease_owner text check (char_length(lease_owner) <= 100),
      add column lease_expires_at timestamptz,
      add column local_cleaned_at timestamptz
    """,
    f"""
    grant update (attempts, next_attempt_at, failure_code, lease_owner,
                  lease_expires_at, local_cleaned_at)
      on table public.media_originals to {MEDIA_ROLE}
    """,
    # What the worker claims: due, received, oldest first.
    """
    create index media_originals_due_idx
      on public.media_originals (created_at)
      where state = 'received'
    """,
    """
    create table public.media_original_events (
      id bigint generated always as identity primary key,
      original_id uuid not null,
      occurred_at timestamptz not null default clock_timestamp(),
      from_state text,
      to_state text not null,
      failure_code text,
      attempts smallint
    )
    """,
    """
    create index media_original_events_original_idx
      on public.media_original_events (original_id, occurred_at)
    """,
    "alter table public.media_original_events enable row level security",
    "alter table public.media_original_events force row level security",
    f"""
    revoke all on table public.media_original_events
      from public, veloraug_app, veloraug_editor, {MEDIA_ROLE}
    """,
    f"grant select on table public.media_original_events to {MEDIA_ROLE}",
    f"""
    create policy media_original_events_media_select
      on public.media_original_events for select to {MEDIA_ROLE} using (true)
    """,
    # Security definer, so a role that may change an original's state writes
    # its history without being able to write history itself.
    """
    create function public.record_media_original_event()
    returns trigger language plpgsql security definer set search_path = '' as $$
    begin
      if tg_op = 'UPDATE' and new.state is not distinct from old.state then
        return null;
      end if;
      insert into public.media_original_events
        (original_id, from_state, to_state, failure_code, attempts)
      values (new.id, case when tg_op = 'UPDATE' then old.state end,
              new.state, new.failure_code, new.attempts);
      return null;
    end
    $$
    """,
    "revoke all on function public.record_media_original_event() from public",
    """
    create trigger media_original_events
      after insert or update of state on public.media_originals
      for each row execute function public.record_media_original_event()
    """,
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "drop trigger media_original_events on public.media_originals",
    "drop function public.record_media_original_event()",
    "drop table public.media_original_events",
    "drop index public.media_originals_due_idx",
    f"""
    revoke update (attempts, next_attempt_at, failure_code, lease_owner,
                   lease_expires_at, local_cleaned_at)
      on table public.media_originals from {MEDIA_ROLE}
    """,
    """
    alter table public.media_originals
      drop column local_cleaned_at,
      drop column lease_expires_at,
      drop column lease_owner,
      drop column failure_code,
      drop column next_attempt_at,
      drop column attempts
    """,
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
