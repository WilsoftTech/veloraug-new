"""Media dashboard: what admins see and the few things they may do.

Revision ID: 0026
Revises: 0025
Create Date: 2026-11-29

Additive only. The API has no media folders, by design, so:
- media_capacity_history: an hourly sample of the media disk, written by the
  worker and kept 30 days, for the dashboard's trend;
- media_cleanup_preview: the worker's dry-run summary by category, every
  ten minutes, so admins see what cleanup would free without the API
  touching a file;
- media_cleanup_requests: an admin asks for named eligible categories to be
  cleaned; the worker does it, only if cleanup is enabled on the server,
  and records the outcome here and in media_cleanup_actions.
And for the editor role, which can read originals but not change them,
three narrow functions: retry a failed original, discard a failed or queued
one, and ask for a cleanup. Each checks that the caller is an admin, and
changes only what it names. Their state changes are recorded by 0022's
history trigger.
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

MEDIA_ROLE = "veloraug_media"
EDITOR_ROLE = "veloraug_editor"
# Only categories the database alone says are safe: never a review one.
REQUESTABLE = (
    "published_leftover",
    "removed_leftover",
    "refused_leftover",
    "stale_workspace",
    "expired_upload",
    "quarantine_expired",
)
_LIST = ", ".join(f"'{c}'" for c in REQUESTABLE)

UPGRADE = [
    """
    create table public.media_capacity_history (
      sampled_at timestamptz primary key,
      free_bytes bigint not null check (free_bytes >= 0),
      total_bytes bigint not null check (total_bytes > 0)
    )
    """,
    """
    create table public.media_cleanup_preview (
      category text primary key check (category ~ '^[a-z][a-z_]{0,39}$'),
      verdict text not null check (verdict in ('eligible', 'review', 'excluded')),
      entries integer not null check (entries >= 0),
      bytes bigint not null check (bytes >= 0),
      sampled_at timestamptz not null
    )
    """,
    f"""
    create table public.media_cleanup_requests (
      id bigint generated always as identity primary key,
      requested_at timestamptz not null default now(),
      requested_by uuid not null,
      categories text[] not null
        check (cardinality(categories) between 1 and 6
               and categories <@ array[{_LIST}]::text[]),
      status text not null default 'pending'
        check (status in ('pending', 'running', 'done', 'refused', 'failed')),
      detail text check (char_length(detail) <= 300),
      run_id uuid,
      bytes_freed bigint check (bytes_freed >= 0),
      finished_at timestamptz
    )
    """,
    """
    create unique index media_cleanup_requests_one_pending_idx
      on public.media_cleanup_requests ((true))
      where status in ('pending', 'running')
    """,
]
for table in (
    "media_capacity_history",
    "media_cleanup_preview",
    "media_cleanup_requests",
):
    UPGRADE += [
        f"alter table public.{table} enable row level security",
        f"alter table public.{table} force row level security",
        f"revoke all on table public.{table} "
        f"from public, veloraug_app, {EDITOR_ROLE}, {MEDIA_ROLE}",
        f"grant select on table public.{table} to {EDITOR_ROLE}",
        f"create policy {table}_editor on public.{table} "
        f"for select to {EDITOR_ROLE} using (true)",
        f"create policy {table}_media on public.{table} "
        f"for all to {MEDIA_ROLE} using (true) with check (true)",
    ]
UPGRADE += [
    f"""
    grant select, insert, delete on table public.media_capacity_history
      to {MEDIA_ROLE}
    """,
    f"""
    grant select, insert, update, delete on table public.media_cleanup_preview
      to {MEDIA_ROLE}
    """,
    f"""
    grant select, update (status, detail, run_id, bytes_freed, finished_at)
      on table public.media_cleanup_requests to {MEDIA_ROLE}
    """,
    """
    create function public.media_caller_is_admin()
    returns boolean language sql stable security definer set search_path = '' as $$
      select exists (
        select from public.admins where user_id = public.current_app_user_id()
      )
    $$
    """,
    """
    create function public.media_retry_original(p_id uuid)
    returns boolean language plpgsql security definer set search_path = '' as $$
    begin
      if not public.media_caller_is_admin() then
        raise exception 'not an admin' using errcode = 'insufficient_privilege';
      end if;
      update public.media_originals
      set state = 'received', updated_at = now(), attempts = 0,
          next_attempt_at = null, failure_code = null, reason = null,
          progress = null, lease_owner = null, lease_expires_at = null
      where id = p_id and state = 'failed';
      return found;
    end
    $$
    """,
    """
    create function public.media_discard_original(p_id uuid)
    returns boolean language plpgsql security definer set search_path = '' as $$
    begin
      if not public.media_caller_is_admin() then
        raise exception 'not an admin' using errcode = 'insufficient_privilege';
      end if;
      -- Failed, or waiting in the queue and not held by a worker.
      update public.media_originals
      set state = 'removing', updated_at = now(), progress = null,
          next_attempt_at = null, lease_owner = null, lease_expires_at = null,
          reason = 'Discarded by an admin.'
      where id = p_id
        and (state = 'failed'
             or (state = 'received'
                 and (lease_expires_at is null or lease_expires_at < now())));
      return found;
    end
    $$
    """,
    """
    create function public.media_request_cleanup(p_categories text[])
    returns bigint language plpgsql security definer set search_path = '' as $$
    declare
      made bigint;
    begin
      if not public.media_caller_is_admin() then
        raise exception 'not an admin' using errcode = 'insufficient_privilege';
      end if;
      insert into public.media_cleanup_requests (requested_by, categories)
      values (public.current_app_user_id(), p_categories)
      returning id into made;
      return made;
    end
    $$
    """,
]
for name in (
    "media_caller_is_admin()",
    "media_retry_original(uuid)",
    "media_discard_original(uuid)",
    "media_request_cleanup(text[])",
):
    UPGRADE += [
        f"revoke all on function public.{name} from public",
        f"grant execute on function public.{name} to {EDITOR_ROLE}",
    ]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "drop function public.media_request_cleanup(text[])",
    "drop function public.media_discard_original(uuid)",
    "drop function public.media_retry_original(uuid)",
    "drop function public.media_caller_is_admin()",
    "drop table public.media_cleanup_requests",
    "drop table public.media_cleanup_preview",
    "drop table public.media_capacity_history",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
