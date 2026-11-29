# ruff: noqa: F811 (the fixtures imported from test_media_worker)
"""Milestone 5: storage alerts by email. The rules are a pure function of
the facts; the firing/reminder/cleared state is on a real local Postgres, as
veloraug_media; SMTP is faked. See app/media_alerts.py.
"""

import smtplib

import psycopg
import pytest

from app import media_alerts
from app.media_alerts import (
    Alert,
    Alerts,
    AlertSettings,
    Facts,
    Mailer,
    evaluate,
    gather,
    heartbeat_facts,
)
from app.media_worker import Policy, Worker
from tests.db_support import needs_database
from tests.test_media_worker import (  # noqa: F401 (fixtures)
    folders,
    media_database,
    new_original,
    quiet_queue,
)

SETTINGS = AlertSettings(
    smtp_host="smtp.example.test",
    smtp_username="alerts@example.test",
    smtp_password="app-password-not-shown",
    email_to="owner@example.test",
)


def keys(alerts):
    return sorted(a.key for a in alerts)


# --- The rules -------------------------------------------------------------------


def test_a_healthy_server_raises_nothing():
    facts = Facts(media_used_pct=40, media_free_bytes=300 * 10**9, boot_used_pct=5)
    assert evaluate(facts, SETTINGS) == []


def test_disk_levels_and_the_boot_disk():
    warn = evaluate(Facts(media_used_pct=78, media_free_bytes=1), SETTINGS)
    assert [(a.key, a.severity) for a in warn] == [("media_disk", "warning")]
    crit = evaluate(Facts(media_used_pct=91, media_free_bytes=1), SETTINGS)
    assert crit[0].severity == "critical"
    boot = evaluate(Facts(boot_used_pct=96, boot_free_bytes=8 * 10**9), SETTINGS)
    assert keys(boot) == ["boot_disk"]


def test_each_rule_fires_on_its_own_condition():
    facts = Facts(
        storage_problem="marker_missing",
        waiting=10,
        oldest_waiting_hours=30,
        stuck={"publishing": (2, 3.0), "removing": (1, 0.5)},
        failed_last_hour=4,
        converter_retrying=2,
        publish_retrying=1,
        stale_leases=1,
        cleanup_failed_day=1,
        stale_uploads=3,
        stale_owed_bytes=5 * 10**9,
        media_free_bytes=10,
        active_owed_bytes=20,
        heartbeat_minutes=12,
    )
    assert keys(evaluate(facts, SETTINGS)) == [
        "abandoned_uploads",
        "cleanup_failures",
        "converter",
        "media_volume",
        "queue_age",
        "remote_storage",
        "repeated_failures",
        "reservations",
        "stale_leases",
        "stuck_publishing",  # removing for half an hour is fine
        "worker_heartbeat",
    ]


def test_every_alert_says_what_to_do_and_names_nothing_private():
    facts = Facts(storage_problem="root_missing", media_used_pct=99, waiting=1)
    for alert in evaluate(facts, SETTINGS):
        assert alert.action
        assert "@" not in alert.summary + alert.detail + alert.action


def test_settings_check_addresses_and_say_when_email_is_ready(monkeypatch):
    assert AlertSettings().email_ready is False  # logged only, by default
    assert SETTINGS.recipients == ["owner@example.test"]
    with pytest.raises(ValueError):
        AlertSettings(email_to="owner@example.test\nBcc: x@evil.test")
    assert "app-password-not-shown" not in repr(SETTINGS)


# --- Sending ---------------------------------------------------------------------


class FakeSMTP:
    sent: list = []
    calls: list = []
    fail = False

    def __init__(self, host, port, timeout=None, context=None):
        FakeSMTP.calls.append(("connect", host, port))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self, context=None):
        FakeSMTP.calls.append(("starttls",))

    def login(self, user, password):
        FakeSMTP.calls.append(("login", user, password))

    def send_message(self, message):
        if FakeSMTP.fail:
            raise smtplib.SMTPServerDisconnected("gone")
        FakeSMTP.sent.append(message)


@pytest.fixture
def smtp():
    FakeSMTP.sent, FakeSMTP.calls, FakeSMTP.fail = [], [], False
    return types_namespace()


def types_namespace():
    import types

    return types.SimpleNamespace(SMTP=FakeSMTP, SMTP_SSL=FakeSMTP)


def test_mail_goes_over_starttls_with_the_login(smtp):
    Mailer(SETTINGS, smtp).send("[VeloraUG] subject", "body")

    assert FakeSMTP.calls == [
        ("connect", "smtp.example.test", 587),
        ("starttls",),
        ("login", "alerts@example.test", "app-password-not-shown"),
    ]
    [message] = FakeSMTP.sent
    assert (message["To"], message["From"]) == (
        "owner@example.test",
        "alerts@example.test",
    )


# --- State, on a real Postgres --------------------------------------------------


@pytest.fixture
def quiet_alerts(owner_url, app_url):
    with psycopg.connect(owner_url) as conn:
        conn.execute("delete from public.media_alerts")
        conn.execute("delete from public.media_capacity")


DISK = Alert("media_disk", "warning", "Media disk 80% used", "detail", "do this")
QUEUE = Alert("queue_age", "warning", "Oldest film has waited 30 h", "", "look")


def passes(owner_url, key, hours):
    """As if the alert was last emailed `hours` ago."""
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_alerts set last_notified_at = now() - "
            "make_interval(hours => %s) where key = %s",
            (hours, key),
        )


@needs_database
def test_an_alert_is_sent_once_reminded_then_cleared_once(
    owner_url, media_database, quiet_alerts, smtp
):
    checker = Alerts(media_database, SETTINGS, "worker", mailer=Mailer(SETTINGS, smtp))

    assert checker.check([DISK, QUEUE]) == [
        "FIRING [warning] Media disk 80% used",
        "FIRING [warning] Oldest film has waited 30 h",
    ]
    assert len(FakeSMTP.sent) == 1  # one email for both
    body = FakeSMTP.sent[0].get_content()
    assert "What to do: do this" in body
    assert "app-password-not-shown" not in body

    # A restart, a minute later: nothing new is sent.
    again = Alerts(media_database, SETTINGS, "worker", mailer=Mailer(SETTINGS, smtp))
    assert again.check([DISK, QUEUE]) == []
    assert len(FakeSMTP.sent) == 1

    passes(owner_url, "media_disk", 7)  # past the 6-hour reminder
    assert again.check([DISK, QUEUE]) == ["STILL  [warning] Media disk 80% used"]

    assert again.check([QUEUE]) == ["CLEARED media_disk"]
    assert again.check([QUEUE]) == []
    assert len(FakeSMTP.sent) == 3
    assert FakeSMTP.sent[-1]["Subject"] == "[VeloraUG] Cleared: media_disk"


@needs_database
def test_a_failed_send_is_tried_again_at_the_next_check(
    owner_url, media_database, quiet_alerts, smtp, caplog
):
    checker = Alerts(media_database, SETTINGS, "worker", mailer=Mailer(SETTINGS, smtp))
    FakeSMTP.fail = True

    assert checker.check([DISK]) == []
    assert "app-password-not-shown" not in caplog.text
    FakeSMTP.fail = False
    assert checker.check([DISK]) == ["FIRING [warning] Media disk 80% used"]
    assert len(FakeSMTP.sent) == 1


@needs_database
def test_without_email_alerts_are_logged_once_not_every_minute(
    owner_url, media_database, quiet_alerts
):
    checker = Alerts(media_database, AlertSettings(), "worker")

    assert checker.check([DISK]) == ["FIRING [warning] Media disk 80% used"]
    assert checker.check([DISK]) == []


@needs_database
def test_the_worker_and_watchdog_never_clear_each_others_alerts(
    owner_url, media_database, quiet_alerts, smtp
):
    mailer = Mailer(SETTINGS, smtp)
    worker = Alerts(media_database, SETTINGS, "worker", mailer=mailer)
    dog = Alerts(
        media_database, SETTINGS, "watchdog", keys={"worker_heartbeat"}, mailer=mailer
    )
    beat = Alert("worker_heartbeat", "critical", "silent", "", "look")

    dog.check([beat])
    assert worker.check([]) == []  # doesn't clear the watchdog's alert
    assert dog.check([beat, DISK]) == []  # ignores keys it doesn't own


@needs_database
def test_the_watchdog_sees_a_silent_worker(owner_url, media_database, quiet_alerts):
    never = heartbeat_facts(media_database)
    assert never.heartbeat_minutes == float("inf")
    assert evaluate(never, SETTINGS)[0].summary == "The media worker has never reported"
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            """
            insert into public.media_capacity (id, sampled_at, free_bytes, total_bytes)
            values (1, now() - interval '61 seconds', 1, 1)
            """
        )
    assert heartbeat_facts(media_database).heartbeat_minutes < 1
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_capacity "
            "set sampled_at = now() - interval '20 minutes'"
        )
    facts = heartbeat_facts(media_database)
    assert [a.key for a in evaluate(facts, SETTINGS)] == ["worker_heartbeat"]


@needs_database
def test_facts_come_from_the_queue_and_the_disks(
    owner_url, media_database, folders, quiet_queue, quiet_alerts
):
    uploads, output = folders
    waiting = new_original(owner_url, uploads)
    stuck = new_original(owner_url, uploads, state="publishing", age_seconds=4 * 3600)
    failed = new_original(owner_url, uploads)
    with psycopg.connect(owner_url) as conn:
        conn.execute(
            "update public.media_originals set created_at = now() - interval '30 "
            "hours' where id = %s",
            (waiting,),
        )
        conn.execute(
            "update public.media_originals set state = 'failed' where id = %s",
            (failed,),
        )
    worker = Worker(media_database, uploads, output, policy=Policy())
    facts = gather(
        media_database, worker, SETTINGS.model_copy(update={"boot_path": str(uploads)})
    )

    assert facts.storage_problem is None
    assert facts.media_used_pct is not None and facts.boot_used_pct is not None
    assert facts.waiting == 1 and facts.oldest_waiting_hours >= 29.9
    assert facts.stuck["publishing"][0] == 1 and facts.stuck["publishing"][1] >= 3.9
    assert facts.failed_last_hour >= 1
    assert stuck


@needs_database
def test_the_worker_checks_alerts_even_while_the_volume_is_missing(
    owner_url, media_database, folders, quiet_queue, quiet_alerts
):
    uploads, output = folders
    worker = Worker(
        media_database,
        uploads,
        output,
        policy=Policy(root_marker=".veloraug-media-volume"),
        alerts=Alerts(media_database, AlertSettings(), "worker"),
    )

    lines = worker.check_alerts()

    assert "FIRING [critical] Media volume not usable (marker_missing)" in lines


def test_test_email_needs_settings(capsys, monkeypatch):
    for name in ("VELORAUG_ALERT_SMTP_HOST", "VELORAUG_ALERT_EMAIL_TO"):
        monkeypatch.delenv(name, raising=False)
    assert media_alerts.main(["test-email"]) == 1
    assert media_alerts.main(["nonsense"]) == 2
