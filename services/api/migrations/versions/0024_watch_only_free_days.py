"""Free days are for watching only, on their own device and stream limits.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-01

passes.can_download says whether a pass allows downloads. The database sets
it as each pass is made: true for a payment's pass, false for any other. A
check keeps it so, and the API's roles can't update it. A stored column
rather than one worked out from the pass's source each time: the download
check, the app and the admin pages read one flag, and the database still
guarantees it can't drift from the source.

Free days no longer take their plan's device and stream limits. Each grant
keeps the limits it was given, from the settings free_days_max_devices and
free_days_max_streams (1 and 1 unless an admin changes them), and its pass
matches its grant. The plan still names the free days.

Existing grants become watch-only now. Their limits stay as they were given,
so no one's devices are cut in the middle of free days already running.
"""

from alembic import op

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

EDITOR_ROLE = "veloraug_editor"
PASS_LOCK = 6
MAX_DEVICES = 3

OLD_KEYS = (
    "support_email",
    "support_phone",
    "support_whatsapp",
    "maintenance",
    "maintenance_message",
    "payment_timeout_minutes",
    "pass_reminder_days",
    "default_language",
)
NEW_KEYS = (*OLD_KEYS, "free_days_max_devices", "free_days_max_streams")


def _keys_check(keys: tuple[str, ...]) -> str:
    return f"check (key in ({', '.join(f"'{k}'" for k in keys)}))"


# As 0018's, with the grant's own limits, and can_download set from the
# source.
CHECK_PASS = """
create or replace function public.check_pass_payment()
returns trigger
language plpgsql
set search_path = ''
as $$
declare
  paid record;
  given record;
begin
  if new.grant_id is not null then
    select g.user_id, g.plan_id, g.days, g.max_devices, g.max_streams
      into given
      from public.pass_grants g where g.id = new.grant_id;
    if given is null
       or given.user_id <> new.user_id
       or given.plan_id <> new.plan_id
       or given.max_devices <> new.max_devices
       or given.max_streams <> new.max_streams
       or new.ends_at <> new.starts_at + make_interval(days => given.days) then
      raise exception 'a granted pass matches its grant'
        using errcode = 'check_violation';
    end if;
    new.can_download := false;
    return new;
  end if;
  select p.user_id, p.state, p.days, p.plan_id, p.max_devices,
         p.max_streams
    into paid
    from public.payments p where p.id = new.payment_id;
  if paid is null
     or paid.state <> 'completed'
     or paid.user_id <> new.user_id
     or paid.plan_id <> new.plan_id
     or paid.max_devices <> new.max_devices
     or paid.max_streams <> new.max_streams
     or new.ends_at <> new.starts_at + make_interval(days => paid.days) then
    raise exception 'a pass needs a completed payment of the same plan and length'
      using errcode = 'check_violation';
  end if;
  new.can_download := true;
  return new;
end
$$
"""

# As 0018's, with the free-days limits from the settings, kept on the grant.
GRANT_PASS = f"""
create or replace function public.grant_pass(
  target uuid, plan text, days integer, why text, admin uuid
)
returns uuid language plpgsql volatile security definer
set search_path = '' as $$
declare
  chosen record;
  devices integer;
  streams integer;
  last_end timestamptz;
  starts timestamptz;
  grant_id uuid;
  pass_id uuid;
begin
  select pp.id into chosen from public.pass_plans pp where pp.id = plan;
  if chosen is null then
    raise exception 'no plan %', plan using errcode = 'no_data_found';
  end if;
  select (s.value #>> '{{}}')::integer into devices
    from public.app_settings s where s.key = 'free_days_max_devices';
  select (s.value #>> '{{}}')::integer into streams
    from public.app_settings s where s.key = 'free_days_max_streams';
  devices := least(greatest(coalesce(devices, 1), 1), {MAX_DEVICES});
  streams := least(greatest(coalesce(streams, 1), 1), {MAX_DEVICES});
  perform pg_advisory_xact_lock(hashtextextended(target::text, {PASS_LOCK}));
  select max(s.ends_at) into last_end from public.passes s
    where s.user_id = target and s.revoked_at is null and s.ends_at > now();
  starts := greatest(now(), coalesce(last_end, now()));
  insert into public.pass_grants (user_id, plan_id, days, reason, granted_by,
      max_devices, max_streams)
    values (target, plan, days, btrim(why), admin, devices, streams)
    returning id into grant_id;
  insert into public.passes (user_id, grant_id, starts_at, ends_at, plan_id,
      max_devices, max_streams)
    values (target, grant_id, starts, starts + make_interval(days => days),
      plan, devices, streams)
    returning id into pass_id;
  return pass_id;
end;
$$
"""

UPGRADE = [
    # --- Each grant's own limits -------------------------------------------
    "alter table public.pass_grants add column max_devices integer, "
    "add column max_streams integer",
    """
    update public.pass_grants g
    set max_devices = s.max_devices, max_streams = s.max_streams
    from public.passes s where s.grant_id = g.id
    """,
    """
    update public.pass_grants g
    set max_devices = pp.max_devices, max_streams = pp.max_streams
    from public.pass_plans pp
    where pp.id = g.plan_id and g.max_devices is null
    """,
    f"""
    alter table public.pass_grants
      alter column max_devices set not null,
      alter column max_streams set not null,
      add constraint pass_grants_limits check (
        max_devices between 1 and {MAX_DEVICES}
        and max_streams between 1 and {MAX_DEVICES})
    """,
    # --- Only a payment's pass downloads -----------------------------------
    "alter table public.passes add column can_download boolean not null default false",
    # As the owner, so check_pass_move lets it through.
    "update public.passes set can_download = true where payment_id is not null",
    """
    alter table public.passes add constraint passes_download_only_paid
      check (not can_download or payment_id is not null)
    """,
    CHECK_PASS,
    GRANT_PASS,
    # --- The settings -------------------------------------------------------
    "alter table public.app_settings drop constraint app_settings_key_check",
    f"alter table public.app_settings add constraint app_settings_key_check "
    f"{_keys_check(NEW_KEYS)}",
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "delete from public.app_settings where key in "
    "('free_days_max_devices', 'free_days_max_streams')",
    "alter table public.app_settings drop constraint app_settings_key_check",
    f"alter table public.app_settings add constraint app_settings_key_check "
    f"{_keys_check(OLD_KEYS)}",
    # 0018's grant_pass and trigger, which take the plan's limits.
    f"""
    create or replace function public.grant_pass(
      target uuid, plan text, days integer, why text, admin uuid
    )
    returns uuid language plpgsql volatile security definer
    set search_path = '' as $$
    declare
      chosen record;
      last_end timestamptz;
      starts timestamptz;
      grant_id uuid;
      pass_id uuid;
    begin
      select pp.id, pp.max_devices, pp.max_streams into chosen
        from public.pass_plans pp where pp.id = plan;
      if chosen is null then
        raise exception 'no plan %', plan using errcode = 'no_data_found';
      end if;
      perform pg_advisory_xact_lock(hashtextextended(target::text, {PASS_LOCK}));
      select max(s.ends_at) into last_end from public.passes s
        where s.user_id = target and s.revoked_at is null and s.ends_at > now();
      starts := greatest(now(), coalesce(last_end, now()));
      insert into public.pass_grants (user_id, plan_id, days, reason, granted_by)
        values (target, plan, days, btrim(why), admin)
        returning id into grant_id;
      insert into public.passes (user_id, grant_id, starts_at, ends_at, plan_id,
          max_devices, max_streams)
        values (target, grant_id, starts, starts + make_interval(days => days),
          plan, chosen.max_devices, chosen.max_streams)
        returning id into pass_id;
      return pass_id;
    end;
    $$
    """,
    """
    create or replace function public.check_pass_payment()
    returns trigger
    language plpgsql
    set search_path = ''
    as $$
    declare
      paid record;
      given record;
      plan record;
    begin
      if new.grant_id is not null then
        select g.user_id, g.plan_id, g.days into given
          from public.pass_grants g where g.id = new.grant_id;
        select pp.max_devices, pp.max_streams into plan
          from public.pass_plans pp where pp.id = new.plan_id;
        if given is null
           or given.user_id <> new.user_id
           or given.plan_id <> new.plan_id
           or plan.max_devices <> new.max_devices
           or plan.max_streams <> new.max_streams
           or new.ends_at <> new.starts_at + make_interval(days => given.days) then
          raise exception 'a granted pass matches its grant'
            using errcode = 'check_violation';
        end if;
        return new;
      end if;
      select p.user_id, p.state, p.days, p.plan_id, p.max_devices,
             p.max_streams
        into paid
        from public.payments p where p.id = new.payment_id;
      if paid is null
         or paid.state <> 'completed'
         or paid.user_id <> new.user_id
         or paid.plan_id <> new.plan_id
         or paid.max_devices <> new.max_devices
         or paid.max_streams <> new.max_streams
         or new.ends_at <> new.starts_at + make_interval(days => paid.days) then
        raise exception 'a pass needs a completed payment of the same plan and length'
          using errcode = 'check_violation';
      end if;
      return new;
    end
    $$
    """,
    "alter table public.passes drop constraint passes_download_only_paid",
    "alter table public.passes drop column can_download",
    "alter table public.pass_grants drop constraint pass_grants_limits",
    "alter table public.pass_grants drop column max_streams, drop column max_devices",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
