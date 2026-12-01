"""Downloads on paid plans: one per device, per title, per pass.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-01

Each download asked for on a paid pass is a claim: the pass, the device,
the item (a movie, or one episode) and the grant's end. A pass allows each
item to be downloaded once on each device, and on at most as many devices
as the pass allows. A new pass, bought or renewed, starts again.

A claim is pending while its grant can still fetch the file, and holds its
place: so two devices at once can't both take the last one. The media
gateway reports when the file has been sent all the way through, and the
claim is completed: that device has used its download of that item on that
pass. A claim not completed by the grant's end expires, and its place is
free again: a failed download can be tried again.

- A trigger checks each new claim, under the viewer's pass lock: the pass
  is the viewer's, running and allows downloads; the device is the
  viewer's and registered; and the item's places aren't all taken.
- public.download_claim_status and public.complete_download answer and act
  for the gateway, through the API, on a claim alone: nothing about the
  viewer travels either way.
- Admins can reset a claim, for a support case: its place is free again.
"""

from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

APP_ROLE = "veloraug_app"
EDITOR_ROLE = "veloraug_editor"
PASS_LOCK = 6

CHECK_CLAIM = f"""
create function public.check_download_claim()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  held record;
  pass_row record;
begin
  perform pg_advisory_xact_lock(hashtextextended(new.user_id::text, {PASS_LOCK}));
  select s.user_id, s.can_download, s.starts_at, s.ends_at, s.revoked_at,
         s.max_devices
    into pass_row
    from public.passes s where s.id = new.pass_id;
  if pass_row is null
     or pass_row.user_id <> new.user_id
     or not pass_row.can_download
     or pass_row.revoked_at is not null
     or pass_row.starts_at > now() or pass_row.ends_at <= now() then
    raise exception 'a download needs the viewer''s running paid pass'
      using errcode = 'check_violation';
  end if;
  if not exists (
    select from public.devices d
    where d.id = new.device_id and d.user_id = new.user_id
      and d.revoked_at is null
  ) then
    raise exception 'a download needs the viewer''s registered device'
      using errcode = 'check_violation';
  end if;
  select count(*) filter (where c.device_id = new.device_id) as mine,
         count(*) as taken
    into held
    from public.download_claims c
    where c.pass_id = new.pass_id and c.item_id = new.item_id
      and (c.state = 'completed'
        or (c.state = 'pending' and c.expires_at > now()));
  if held.mine > 0 then
    raise exception 'this device has this download already'
      using errcode = 'unique_violation';
  end if;
  if held.taken >= pass_row.max_devices then
    raise exception 'every device this pass allows has downloaded this'
      using errcode = 'check_violation';
  end if;
  return new;
end
$$
"""

STATUS = """
create function public.download_claim_status(claim uuid)
returns table (open boolean, until timestamptz)
language sql stable security definer set search_path = '' as $$
  select c.state = 'pending' and c.expires_at > now(), c.expires_at
  from public.download_claims c where c.id = claim
$$
"""

# Completed only once, from pending; or from expired, if the device has
# taken no other place for the item since.
COMPLETE = """
create function public.complete_download(claim uuid)
returns boolean
language plpgsql volatile security definer set search_path = '' as $$
declare
  found_claim record;
begin
  select c.* into found_claim from public.download_claims c
    where c.id = claim for update;
  if found_claim is null or found_claim.state not in ('pending', 'expired') then
    return coalesce(found_claim.state = 'completed', false);
  end if;
  if found_claim.state = 'expired' and exists (
    select from public.download_claims o
    where o.pass_id = found_claim.pass_id and o.item_id = found_claim.item_id
      and o.device_id = found_claim.device_id and o.id <> found_claim.id
      and (o.state = 'completed'
        or (o.state = 'pending' and o.expires_at > now()))
  ) then
    return false;
  end if;
  update public.download_claims
    set state = 'completed', completed_at = now()
    where id = claim;
  return true;
end;
$$
"""

UPGRADE = [
    """
    create table public.download_claims (
      id uuid primary key default gen_random_uuid(),
      user_id uuid not null,
      pass_id uuid not null references public.passes (id),
      device_id uuid not null references public.devices (id),
      item_id uuid not null references public.items (id) on delete cascade,
      -- The file's name, as the viewer saw it, for admins' support.
      title text not null check (char_length(title) between 1 and 120),
      state text not null default 'pending'
        check (state in ('pending', 'completed', 'expired', 'reset')),
      created_at timestamptz not null default now(),
      expires_at timestamptz not null,
      completed_at timestamptz,
      reset_at timestamptz,
      reset_by uuid,
      check (expires_at > created_at),
      check ((state = 'completed') = (completed_at is not null)
        or (state = 'reset' and reset_at is not null)),
      check ((state = 'reset') = (reset_at is not null and reset_by is not null))
    )
    """,
    "create index download_claims_pass_item_idx "
    "on public.download_claims (pass_id, item_id)",
    "create index download_claims_user_idx "
    "on public.download_claims (user_id, created_at desc)",
    "alter table public.download_claims enable row level security",
    "alter table public.download_claims force row level security",
    "revoke all on table public.download_claims from public",
    CHECK_CLAIM,
    """
    create trigger download_claims_check before insert on public.download_claims
      for each row execute function public.check_download_claim()
    """,
    # The viewer's own: see them, make a pending one, and let a lapsed one
    # go. Only pending can become expired: nothing else changes here.
    f"grant select, insert on table public.download_claims to {APP_ROLE}",
    f"grant update (state) on table public.download_claims to {APP_ROLE}",
    f"""
    create policy download_claims_own_read on public.download_claims
      for select to {APP_ROLE}
      using (user_id::text = current_setting('app.user_id', true))
    """,
    f"""
    create policy download_claims_own_make on public.download_claims
      for insert to {APP_ROLE}
      with check (user_id::text = current_setting('app.user_id', true)
        and state = 'pending')
    """,
    f"""
    create policy download_claims_own_lapse on public.download_claims
      for update to {APP_ROLE}
      using (user_id::text = current_setting('app.user_id', true)
        and state = 'pending' and expires_at <= now())
      with check (state = 'expired')
    """,
    # Admins: see every claim, and reset one.
    f"grant select on table public.download_claims to {EDITOR_ROLE}",
    f"grant update (state, reset_at, reset_by) on table public.download_claims "
    f"to {EDITOR_ROLE}",
    f"create policy download_claims_editor_read on public.download_claims "
    f"for select to {EDITOR_ROLE} using (true)",
    f"create policy download_claims_editor_reset on public.download_claims "
    f"for update to {EDITOR_ROLE} using (state in ('pending', 'completed')) "
    f"with check (state = 'reset')",
    STATUS,
    "revoke all on function public.download_claim_status(uuid) from public",
    f"grant execute on function public.download_claim_status(uuid) to {APP_ROLE}",
    COMPLETE,
    "revoke all on function public.complete_download(uuid) from public",
    f"grant execute on function public.complete_download(uuid) to {APP_ROLE}",
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "drop function public.complete_download(uuid)",
    "drop function public.download_claim_status(uuid)",
    "drop table public.download_claims",
    "drop function public.check_download_claim()",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
