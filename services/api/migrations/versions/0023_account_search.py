"""Admins find any account, not only those with a pass.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-01

Every account is a Neon Auth user, and neon_auth is Neon's schema: the API's
roles read nothing of it. As migration 0005's verified_user_id, two functions
run as the migration's owner and answer only an account's ID, email, name,
when it joined and whether it is verified or banned:

- public.find_accounts(q, max_rows, skip): by part of an email or a name, or
  an exact account ID, newest first. No search lists the newest accounts.
- public.account_by_id(target): one account, for its detail page.

Both answer only while the request acts for an admin (app.user_id, which
Database.as_user sets, is in public.admins), so the editor role can't list
accounts outside the admin routes.
"""

from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

EDITOR_ROLE = "veloraug_editor"
MAX_ROWS = 100
UUID_PATTERN = "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"

# The columns both functions answer, from Neon Auth's (Better Auth's) table.
RETURNS = """
returns table (
  user_id uuid, email text, name text, joined_at timestamptz,
  email_verified boolean, banned boolean
)
"""

# The caller acts for an admin, or the function answers nothing.
IS_ADMIN = """
  if not exists (
    select from public.admins a
    where a.user_id::text = current_setting('app.user_id', true)
  ) then
    return;
  end if;
"""

UPGRADE = [
    f"""
    create function public.find_accounts(q text, max_rows integer, skip integer)
    {RETURNS}
    language plpgsql stable security definer
    set search_path = '' as $$
    declare
      text_q text := lower(btrim(coalesce(q, '')));
      pattern text;
      exact uuid;
    begin
      {IS_ADMIN}
      if max_rows is null or max_rows < 1 or max_rows > {MAX_ROWS}
         or skip is null or skip < 0 then
        raise exception 'bad page' using errcode = 'invalid_parameter_value';
      end if;
      if char_length(text_q) > 120 then
        raise exception 'search too long' using errcode = 'invalid_parameter_value';
      end if;
      if text_q ~ '{UUID_PATTERN}' then
        exact := text_q::uuid;
      end if;
      -- The search is literal: %, _ and \\ match only themselves.
      pattern := '%' || replace(replace(replace(text_q, '\\', '\\\\'),
        '%', '\\%'), '_', '\\_') || '%';
      return query
        select u.id::uuid, u.email::text, u.name::text, u."createdAt"::timestamptz,
          u."emailVerified", coalesce(u.banned, false)
        from neon_auth."user" u
        where text_q = ''
           or u.id::text = exact::text
           or lower(u.email) like pattern escape '\\'
           or lower(coalesce(u.name, '')) like pattern escape '\\'
        order by u."createdAt" desc, u.id
        limit max_rows offset skip;
    end;
    $$
    """,
    "revoke all on function public.find_accounts(text, integer, integer) from public",
    f"grant execute on function public.find_accounts(text, integer, integer) "
    f"to {EDITOR_ROLE}",
    f"""
    create function public.account_by_id(target uuid)
    {RETURNS}
    language plpgsql stable security definer
    set search_path = '' as $$
    begin
      {IS_ADMIN}
      return query
        select u.id::uuid, u.email::text, u.name::text, u."createdAt"::timestamptz,
          u."emailVerified", coalesce(u.banned, false)
        from neon_auth."user" u where u.id::text = target::text;
    end;
    $$
    """,
    "revoke all on function public.account_by_id(uuid) from public",
    f"grant execute on function public.account_by_id(uuid) to {EDITOR_ROLE}",
]

# For local test databases only. Never downgrade a hosted branch.
DOWNGRADE = [
    "drop function public.account_by_id(uuid)",
    "drop function public.find_accounts(text, integer, integer)",
]


def upgrade() -> None:
    for statement in UPGRADE:
        op.execute(statement)


def downgrade() -> None:
    for statement in DOWNGRADE:
        op.execute(statement)
