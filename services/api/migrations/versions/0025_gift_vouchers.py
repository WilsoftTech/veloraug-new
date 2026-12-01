"""Gift vouchers: days an admin gives one account, redeemed once.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-01

A voucher belongs to one account: days, the plan that names them, device
and stream limits (from the free-days settings unless the admin chose
others), and a date to redeem it by. It is emailed to the account with a
code. Only the code's SHA-256 is kept: each email is sent with a new code,
so resending makes the old one useless. The account holder can also redeem
it in the app with one tap, without the code.

public.redeem_voucher(voucher, code_hash) redeems a voucher of the account
the request acts for (app.user_id), named by its ID or by its code's hash.
It takes the voucher's row lock and the viewer's pass lock, makes a pass,
queued after any other as a grant's is, and marks the voucher redeemed in
one transaction: a voucher is redeemed once, however many try at once. It
answers why it couldn't: not_found, redeemed, expired or revoked.

A voucher's pass is watch-only, as free days are (0024): a pass is a
payment's, a grant's or a voucher's, and only a payment's downloads. It
ends when its days end, as every pass does.

Emails: the API sends them with Resend. email_state is pending until the
first try, sending while one is under way, then sent or failed; a failed
one is tried again, and an admin can resend.
"""

from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

APP_ROLE = "veloraug_app"
EDITOR_ROLE = "veloraug_editor"
PASS_LOCK = 6
MAX_DEVICES = 3

# As 0024's, with a voucher's pass, which matches its voucher.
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
  if new.voucher_id is not null then
    select v.recipient as user_id, v.plan_id, v.days, v.max_devices,
           v.max_streams
      into given
      from public.vouchers v where v.id = new.voucher_id;
    if given is null
       or given.user_id <> new.user_id
       or given.plan_id <> new.plan_id
       or given.max_devices <> new.max_devices
       or given.max_streams <> new.max_streams
       or new.ends_at <> new.starts_at + make_interval(days => given.days) then
      raise exception 'a voucher''s pass matches its voucher'
        using errcode = 'check_violation';
    end if;
    new.can_download := false;
    return new;
  end if;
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

REDEEM = f"""
create function public.redeem_voucher(target uuid, given_hash bytea)
returns table (outcome text, pass_id uuid)
language plpgsql volatile security definer
set search_path = '' as $$
declare
  viewer text := current_setting('app.user_id', true);
  gift record;
  last_end timestamptz;
  starts timestamptz;
  made uuid;
begin
  if viewer is null or viewer = '' or (target is null) = (given_hash is null) then
    return query select 'not_found'::text, null::uuid;
    return;
  end if;
  select v.* into gift from public.vouchers v
    where v.recipient::text = viewer
      and (v.id = target or v.code_hash = given_hash)
    for update;
  if gift is null then
    return query select 'not_found'::text, null::uuid;
    return;
  end if;
  if gift.redeemed_at is not null then
    return query select 'redeemed'::text, gift.redeemed_pass_id;
    return;
  end if;
  if gift.revoked_at is not null then
    return query select 'revoked'::text, null::uuid;
    return;
  end if;
  if gift.redeem_by <= now() then
    return query select 'expired'::text, null::uuid;
    return;
  end if;
  perform pg_advisory_xact_lock(
    hashtextextended(gift.recipient::text, {PASS_LOCK}));
  select max(s.ends_at) into last_end from public.passes s
    where s.user_id = gift.recipient and s.revoked_at is null
      and s.ends_at > now();
  starts := greatest(now(), coalesce(last_end, now()));
  insert into public.passes (user_id, voucher_id, starts_at, ends_at, plan_id,
      max_devices, max_streams)
    values (gift.recipient, gift.id, starts,
      starts + make_interval(days => gift.days), gift.plan_id,
      gift.max_devices, gift.max_streams)
    returning id into made;
  update public.vouchers set redeemed_at = now(), redeemed_pass_id = made
    where id = gift.id;
  return query select 'redeemed_now'::text, made;
end;
$$
"""

# What the viewer may see of their own vouchers: never the code's hash, or
# the email's workings.
VIEWER_COLUMNS = (
    "id, recipient, plan_id, days, max_devices, max_streams, note, redeem_by, "
    "created_at, redeemed_at, redeemed_pass_id, revoked_at"
)

UPGRADE = [
    f"""
    create table public.vouchers (
      id uuid primary key default gen_random_uuid(),
      recipient uuid not null,
      plan_id text not null references public.pass_plans (id),
      days integer not null check (days between 1 and 90),
      max_devices integer not null check (max_devices between 1 and {MAX_DEVICES}),
      max_streams integer not null check (max_streams between 1 and {MAX_DEVICES}),
      note text check (note is null or char_length(note) between 1 and 300),
      redeem_by timestamptz not null,
      -- SHA-256 of the code in the last email sent. Never the code.
      code_hash bytea not null unique check (octet_length(code_hash) = 32),
      created_by uuid not null,
      created_at timestamptz not null default now(),
      redeemed_at timestamptz,
      redeemed_pass_id uuid,
      revoked_at timestamptz,
      revoked_by uuid,
      email_state text not null default 'pending'
        check (email_state in ('pending', 'sending', 'sent', 'failed')),
      email_attempts integer not null default 0 check (email_attempts >= 0),
      email_tried_at timestamptz,
      email_sent_at timestamptz,
      check (redeem_by > created_at),
      check ((redeemed_at is null) = (redeemed_pass_id is null)),
      check (redeemed_at is null or revoked_at is null),
      check ((revoked_at is null) = (revoked_by is null))
    )
    """,
    "create index vouchers_recipient_idx "
    "on public.vouchers (recipient, created_at desc)",
    "create index vouchers_created_idx on public.vouchers (created_at desc)",
    "alter table public.vouchers enable row level security",
    "alter table public.vouchers force row level security",
    "revoke all on table public.vouchers from public",
    # Admins make, list, resend and revoke vouchers. Redeeming is only
    # through redeem_voucher.
    f"grant select, insert on table public.vouchers to {EDITOR_ROLE}",
    f"grant update (code_hash, revoked_at, revoked_by, email_state, "
    f"email_attempts, email_tried_at, email_sent_at) on table public.vouchers "
    f"to {EDITOR_ROLE}",
    f"create policy vouchers_editor_read on public.vouchers for select "
    f"to {EDITOR_ROLE} using (true)",
    f"create policy vouchers_editor_make on public.vouchers for insert "
    f"to {EDITOR_ROLE} with check (redeemed_at is null and revoked_at is null)",
    # The columns granted are all an admin can change; a redeemed voucher
    # can't be revoked (the table's check), and its email can still be
    # marked sent.
    f"create policy vouchers_editor_change on public.vouchers for update "
    f"to {EDITOR_ROLE} using (true) with check (true)",
    # Viewers see their own, without the code's hash or the email's state.
    f"grant select ({VIEWER_COLUMNS}) on table public.vouchers to {APP_ROLE}",
    f"""
    create policy vouchers_own on public.vouchers for select to {APP_ROLE}
      using (recipient::text = current_setting('app.user_id', true))
    """,
    # A pass is a payment's, a grant's or a voucher's: exactly one.
    "alter table public.passes add column voucher_id uuid unique "
    "references public.vouchers (id)",
    "alter table public.passes drop constraint passes_paid_or_granted",
    """
    alter table public.passes add constraint passes_one_source
      check (num_nonnulls(payment_id, grant_id, voucher_id) = 1)
    """,
    "alter table public.vouchers add constraint vouchers_redeemed_pass_fk "
    "foreign key (redeemed_pass_id) references public.passes (id)",
    CHECK_PASS,
    REDEEM,
    "revoke all on function public.redeem_voucher(uuid, bytea) from public",
    f"grant execute on function public.redeem_voucher(uuid, bytea) to {APP_ROLE}",
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "drop function public.redeem_voucher(uuid, bytea)",
    "delete from public.passes where voucher_id is not null",
    "alter table public.vouchers drop constraint vouchers_redeemed_pass_fk",
    "alter table public.passes drop constraint passes_one_source",
    "alter table public.passes drop column voucher_id",
    """
    alter table public.passes add constraint passes_paid_or_granted
      check ((payment_id is null) <> (grant_id is null))
    """,
    # 0024's trigger.
    """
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
    """,
    "drop table public.vouchers",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
