import json
import logging
import uuid
from datetime import datetime

import httpx2
import psycopg
import pytest
from psycopg.rows import dict_row

from app import audit, audit_exporter
from app.main import create_app
from tests.db_support import ADMIN_URL, needs_database


def test_default_app_logging_emits_only_safe_audit_fields(caplog):
    create_app()
    record = audit.event(
        "grant.playback_issued",
        item_id=uuid.uuid4(),
        payment_id="sensitive-marker",
        reason="sensitive-marker",
        count="sensitive-marker",
        token="sensitive-marker",
    )
    assert caplog.records[-1].levelno == logging.INFO
    assert json.loads(caplog.records[-1].getMessage()) == record
    when = datetime.fromisoformat(record["occurred_at"])
    assert when.utcoffset().total_seconds() == 0
    assert "sensitive-marker" not in caplog.text


@needs_database
def test_roles_cannot_edit_audit_and_uncommitted_actions_leave_no_record(
    owner_url, app_url
):
    actor, target, rolled_back = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    with psycopg.connect(owner_url) as conn:
        conn.execute("select set_config('app.user_id', %s, true)", (str(actor),))
        conn.execute("insert into public.admins (user_id) values (%s)", (target,))
        with conn.transaction(force_rollback=True):
            conn.execute(
                "insert into public.admins (user_id) values (%s)", (rolled_back,)
            )
    with psycopg.connect(owner_url) as conn:
        rows = conn.execute(
            "select event, actor_id, target_id, outcome from public.security_events "
            "where target_id = any(%s)",
            ([target, rolled_back],),
        ).fetchall()
    assert rows == [("admin.role_added", actor, target, "committed")]
    with psycopg.connect(app_url, autocommit=True) as conn:
        for sql in (
            "update public.security_events set outcome = 'changed'",
            "delete from public.security_events",
            "truncate public.security_events cascade",
            "insert into public.security_event_deliveries (event_id) "
            "values (gen_random_uuid())",
        ):
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(sql)


@needs_database
def test_export_retries_the_same_record_and_acks_after_sink_accepts(owner_url):
    target = uuid.uuid4()
    with psycopg.connect(owner_url) as conn:
        conn.execute("truncate public.security_events cascade")
        conn.execute("insert into public.admins (user_id) values (%s)", (target,))
    requests = []

    def receive(request):
        data = json.loads(request.content)
        requests.append((request.headers["Idempotency-Key"], data))
        return httpx2.Response(503 if len(requests) == 1 else 204)

    # The disposable test superuser assumes the same restricted group role
    # as the separately provisioned production exporter.
    with (
        psycopg.connect(owner_url, row_factory=dict_row, autocommit=True) as owner,
        httpx2.Client(transport=httpx2.MockTransport(receive)) as client,
    ):
        user = psycopg.conninfo.conninfo_to_dict(ADMIN_URL)
        owner_info = psycopg.conninfo.conninfo_to_dict(owner_url)
        user["dbname"] = owner_info["dbname"]
        with psycopg.connect(**user, row_factory=dict_row, autocommit=True) as conn:
            conn.execute("set role veloraug_audit_reader")
            with pytest.raises(httpx2.HTTPStatusError):
                audit_exporter.deliver(conn, client, "https://sink.example.test/events")
            assert (
                audit_exporter.deliver(conn, client, "https://sink.example.test/events")
                == 1
            )
            assert (
                audit_exporter.deliver(conn, client, "https://sink.example.test/events")
                == 0
            )
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("delete from public.security_event_deliveries")
        assert (
            owner.execute(
                "select count(*) as count from public.security_events"
            ).fetchone()["count"]
            == 1
        )
    assert len(requests) == 2 and requests[0] == requests[1]
    assert requests[0][1]["target_id"] == str(target)
