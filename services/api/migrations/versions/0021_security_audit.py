"""Transactional security audit and independent delivery records.

Revision ID: 0021
Revises: 0020
"""

from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        do $$ begin
          if not exists (select from pg_catalog.pg_roles
                         where rolname = 'veloraug_audit_reader') then
            create role veloraug_audit_reader nologin nosuperuser nocreatedb
              nocreaterole noinherit nobypassrls;
          end if;
        end $$;
        create table public.security_events (
          id uuid primary key default gen_random_uuid(),
          occurred_at timestamptz not null default clock_timestamp(),
          event text not null,
          actor_id uuid,
          actor_kind text not null,
          target_id uuid,
          target_key text,
          outcome text not null
        );
        create index security_events_order
          on public.security_events (occurred_at, id);
        create table public.security_event_deliveries (
          event_id uuid primary key references public.security_events (id),
          delivered_at timestamptz not null default clock_timestamp()
        );
        revoke all on public.security_events, public.security_event_deliveries
          from public, veloraug_app, veloraug_editor, veloraug_media;
        grant select on public.security_events, public.security_event_deliveries
          to veloraug_audit_reader;
        grant insert (event_id) on public.security_event_deliveries
          to veloraug_audit_reader;
    """)
    op.execute("""
        create function public.capture_security_event()
        returns trigger language plpgsql security definer set search_path = '' as $$
        declare
          event_name text;
          target uuid;
          plan text;
          actor uuid := public.current_app_user_id();
          source text := case when actor is null then 'system' else 'account' end;
          result text := 'committed';
        begin
          case tg_table_name
            when 'admins' then
              if tg_op = 'DELETE' then
                event_name := 'admin.role_removed';
                target := old.user_id;
              else
                event_name := 'admin.role_added';
                target := new.user_id;
              end if;
            when 'payments' then
              if tg_op = 'UPDATE' and new.state is not distinct from old.state then
                return null;
              end if;
              event_name := 'payment.state_changed';
              target := new.id;
              result := new.state;
              if current_setting('app.audit_source', true) = 'provider' then
                actor := nullif(current_setting('app.audit_admin_id', true), '')::uuid;
                source := case when actor is null then 'provider' else 'staff' end;
              end if;
            when 'pass_grants' then
              event_name := 'admin.pass_granted';
              target := new.user_id;
              actor := new.granted_by;
              source := 'account';
            when 'pass_plans' then
              if (new.price_ugx, new.for_sale, new.featured) is not distinct from
                 (old.price_ugx, old.for_sale, old.featured) then
                return null;
              end if;
              event_name := 'admin.plan_changed';
              plan := new.id;
          end case;
          insert into public.security_events
            (event, actor_id, actor_kind, target_id, target_key, outcome)
          values (event_name, actor, source, target, plan, result);
          return null;
        end
        $$;
        revoke all on function public.capture_security_event() from public;
        create trigger security_admins after insert or delete on public.admins
          for each row execute function public.capture_security_event();
        create trigger security_payments after insert or update on public.payments
          for each row execute function public.capture_security_event();
        create trigger security_pass_grants after insert on public.pass_grants
          for each row execute function public.capture_security_event();
        create trigger security_pass_plans after update on public.pass_plans
          for each row execute function public.capture_security_event();
    """)


def downgrade() -> None:
    # Disposable test databases only. A deployed audit store must be retained.
    op.execute("""
        drop trigger security_pass_plans on public.pass_plans;
        drop trigger security_pass_grants on public.pass_grants;
        drop trigger security_payments on public.payments;
        drop trigger security_admins on public.admins;
        drop function public.capture_security_event();
        drop table public.security_event_deliveries;
        drop table public.security_events;
    """)
