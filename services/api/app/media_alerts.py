"""Storage and transcoding alerts, by email.

No alert manager runs in production (the Loki rules in
infra/monitoring/security-alerts.yaml need one), so the media worker checks
these rules itself every minute, from what it can see (the media disk, the
container's root filesystem, which is the boot disk, and the queue in Neon),
and emails the owner over SMTP. The worker can't report its own death, so
`python -m app.media_alerts watchdog`, a separate container, checks the
worker's heartbeat (the capacity snapshot it writes every minute).

Each alert has a stable key. Its state is kept in media_alerts, so a restart
never resends: one email when it starts, a reminder every repeat_hours while
it lasts, and one when it clears. Everything due at one check goes in one
email. A failed send is tried again at the next check.

Emails hold counts, sizes, ages, failure codes and what to do, from
docs/operations/MEDIA_STORAGE_RUNBOOK.md: never a credential, a signed URL or
who uploaded what. Without VELORAUG_ALERT_SMTP_HOST and _EMAIL_TO, alerts are
only logged.
"""

import logging
import shutil
import smtplib
import ssl
import sys
import threading
from dataclasses import dataclass, field
from email.message import EmailMessage

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import audit
from app.db import Database, DatabaseUnavailable

logger = logging.getLogger("veloraug.media_alerts")
GIB = 1024**3
RUNBOOK = "docs/operations/MEDIA_STORAGE_RUNBOOK.md"


class AlertSettings(BaseSettings):
    """VELORAUG_ALERT_* environment variables, in alerts.env."""

    model_config = SettingsConfigDict(
        env_prefix="VELORAUG_ALERT_", env_ignore_empty=True, hide_input_in_errors=True
    )

    smtp_host: str | None = None
    smtp_port: int = Field(587, ge=1, le=65535)
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    # STARTTLS on 587, or TLS from the start on 465 (smtp_ssl). Never plain.
    smtp_ssl: bool = False
    email_from: str | None = None
    email_to: str = ""
    repeat_hours: float = Field(6, ge=0.5)
    # Thresholds, all proposed starting values.
    disk_warning_pct: float = Field(75, ge=1, le=100)
    disk_critical_pct: float = Field(85, ge=1, le=100)
    boot_disk_pct: float = Field(85, ge=1, le=100)
    queue_age_hours: float = Field(24, gt=0)
    stuck_hours: float = Field(2, gt=0)
    failed_per_hour: int = Field(3, ge=1)
    heartbeat_minutes: float = Field(5, gt=0)
    boot_path: str = "/"

    @field_validator("email_to")
    @classmethod
    def addresses(cls, value: str) -> str:
        names = [a.strip() for a in value.split(",") if a.strip()]
        for name in names:
            if "@" not in name or any(c in name for c in "\r\n<>"):
                raise ValueError("email_to must be email addresses, comma-separated")
        return ",".join(names)

    @property
    def recipients(self) -> list[str]:
        return [a for a in self.email_to.split(",") if a]

    @property
    def email_ready(self) -> bool:
        return bool(self.smtp_host and self.recipients)


@dataclass(frozen=True)
class Alert:
    key: str
    severity: str  # "warning" or "critical"
    summary: str
    detail: str = ""
    action: str = ""


@dataclass
class Facts:
    """What the rules look at. Gathered by gather(); tests build their own."""

    storage_problem: str | None = None
    media_used_pct: float | None = None
    media_free_bytes: int | None = None
    boot_used_pct: float | None = None
    boot_free_bytes: int | None = None
    oldest_waiting_hours: float = 0
    waiting: int = 0
    stuck: dict[str, tuple[int, float]] = field(default_factory=dict)
    failed_last_hour: int = 0
    converter_retrying: int = 0
    publish_retrying: int = 0
    stale_leases: int = 0
    cleanup_failed_day: int = 0
    stale_uploads: int = 0
    stale_owed_bytes: int = 0
    active_owed_bytes: int = 0
    heartbeat_minutes: float | None = None


def gb(value: int | None) -> str:
    return "?" if value is None else f"{value / 1e9:.1f} GB"


def evaluate(facts: Facts, s: AlertSettings) -> list[Alert]:
    """The alerts firing now. A pure function of the facts."""
    found: list[Alert] = []
    if facts.storage_problem:
        found.append(
            Alert(
                "media_volume",
                "critical",
                f"Media volume not usable ({facts.storage_problem})",
                "The worker has stopped claiming, publishing and removing. Nothing "
                "is being failed or deleted.",
                f"Check the mount: {RUNBOOK} section 6.",
            )
        )
    pct = facts.media_used_pct
    if pct is not None and pct >= s.disk_warning_pct:
        critical = pct >= s.disk_critical_pct
        found.append(
            Alert(
                "media_disk",
                "critical" if critical else "warning",
                f"Media disk {pct:.0f}% used, {gb(facts.media_free_bytes)} free",
                f"{facts.waiting} original(s) waiting to convert; uploads still owe "
                f"{gb(facts.active_owed_bytes)}.",
                f"Pause uploads if it keeps rising; clean up: {RUNBOOK} section 5.",
            )
        )
    if facts.boot_used_pct is not None and facts.boot_used_pct >= s.boot_disk_pct:
        found.append(
            Alert(
                "boot_disk",
                "critical",
                f"Boot disk {facts.boot_used_pct:.0f}% used, "
                f"{gb(facts.boot_free_bytes)} free",
                "The boot disk holds the OS, Docker and logs, not media. Something "
                "is writing where it shouldn't, or Docker needs pruning.",
                "Check `docker system df` and `du -xsh /var/lib/docker /var/log`.",
            )
        )
    if facts.waiting and facts.oldest_waiting_hours >= s.queue_age_hours:
        found.append(
            Alert(
                "queue_age",
                "warning",
                f"Oldest film has waited {facts.oldest_waiting_hours:.0f} h to convert",
                f"{facts.waiting} original(s) waiting.",
                "Check the worker is converting: `ops report` and its logs.",
            )
        )
    for state, (count, hours) in sorted(facts.stuck.items()):
        if count and hours >= s.stuck_hours:
            found.append(
                Alert(
                    f"stuck_{state}",
                    "warning",
                    f"{count} original(s) {state} for {hours:.0f} h",
                    "Publishing and removing free disk; they should take minutes.",
                    "Check R2 and the worker log for 'publishing'/'removing' errors.",
                )
            )
    if facts.failed_last_hour >= s.failed_per_hour:
        found.append(
            Alert(
                "repeated_failures",
                "warning",
                f"{facts.failed_last_hour} original(s) failed in the last hour",
                "Failed originals keep their source and can be requeued.",
                f"`ops report` shows the failure codes; {RUNBOOK} section 2.",
            )
        )
    if facts.converter_retrying >= 2:
        found.append(
            Alert(
                "converter",
                "critical",
                f"The converter isn't answering ({facts.converter_retrying} waiting)",
                "Originals are retried with back-off and fail after a few attempts.",
                "`docker compose ps media-converter`; check its memory limit.",
            )
        )
    if facts.publish_retrying:
        found.append(
            Alert(
                "remote_storage",
                "warning",
                f"Publishing to R2 is failing for {facts.publish_retrying} film(s)",
                "Each is retried with back-off; its files stay on the server.",
                "Check R2's status and the worker log; run scripts/check_r2.py.",
            )
        )
    if facts.stale_leases:
        found.append(
            Alert(
                "stale_leases",
                "warning",
                f"{facts.stale_leases} original(s) held by a worker that stopped",
                "They are put back in the queue automatically once noticed.",
                "If this persists, the worker's recovery isn't running: restart it.",
            )
        )
    if facts.cleanup_failed_day:
        found.append(
            Alert(
                "cleanup_failures",
                "warning",
                f"{facts.cleanup_failed_day} cleanup action(s) failed in 24 h",
                "The files are still there.",
                "`ops cleanup-history` shows which and why.",
            )
        )
    if facts.stale_uploads:
        found.append(
            Alert(
                "abandoned_uploads",
                "warning",
                f"{facts.stale_uploads} upload(s) idle over a day",
                f"They would owe {gb(facts.stale_owed_bytes)} if they resumed.",
                f"Review: `ops report`; {RUNBOOK} section 4.",
            )
        )
    if (
        facts.media_free_bytes is not None
        and facts.active_owed_bytes > facts.media_free_bytes
    ):
        found.append(
            Alert(
                "reservations",
                "critical",
                "Uploads in progress owe more than the disk has free",
                f"Owed {gb(facts.active_owed_bytes)}, free "
                f"{gb(facts.media_free_bytes)}.",
                f"Pause uploads now: {RUNBOOK} section 3.",
            )
        )
    if (
        facts.heartbeat_minutes is not None
        and facts.heartbeat_minutes >= s.heartbeat_minutes
    ):
        found.append(
            Alert(
                "worker_heartbeat",
                "critical",
                "The media worker has never reported"
                if facts.heartbeat_minutes == float("inf")
                else f"The media worker hasn't reported for "
                f"{facts.heartbeat_minutes:.0f} minutes",
                "Nothing converts or publishes, and upload admission can't judge "
                "the disk.",
                "`docker compose ps media-worker` and its logs.",
            )
        )
    return found


def usage_pct(path) -> tuple[float, int]:
    usage = shutil.disk_usage(path)
    return 100 * (usage.total - usage.free) / usage.total, usage.free


def gather(database: Database, worker, s: AlertSettings) -> Facts:
    """The facts the worker can see. `worker` is a media_worker.Worker."""
    facts = Facts(storage_problem=worker.storage_problem())
    if facts.storage_problem is None:
        facts.media_used_pct, facts.media_free_bytes = usage_pct(worker.output_dir)
    try:
        facts.boot_used_pct, facts.boot_free_bytes = usage_pct(s.boot_path)
    except OSError:
        pass
    with database.anonymous() as conn:
        waiting, oldest = conn.execute(
            """
            select count(*),
                   coalesce(extract(epoch from now() - min(created_at)), 0) / 3600
            from public.media_originals where state = 'received'
            """
        ).fetchone()
        facts.waiting, facts.oldest_waiting_hours = waiting, float(oldest)
        for state, count, hours in conn.execute(
            """
            select state, count(*),
                   extract(epoch from now() - min(updated_at)) / 3600
            from public.media_originals
            where state in ('publishing', 'removing') group by state
            """
        ):
            facts.stuck[state] = (count, float(hours))
        (facts.failed_last_hour,) = conn.execute(
            """
            select count(*) from public.media_original_events
            where to_state = 'failed' and occurred_at > now() - interval '1 hour'
            """
        ).fetchone()
        facts.converter_retrying, facts.publish_retrying, facts.stale_leases = (
            conn.execute(
                """
                select
                  count(*) filter (where state = 'received' and attempts >= 2
                    and failure_code in ('converter_unavailable', 'converter_io')),
                  count(*) filter (where state = 'publishing' and attempts >= 3
                    and failure_code in ('publish_failed', 'verification_failed')),
                  count(*) filter (where state in ('checking', 'converting')
                    and lease_expires_at < now() - interval '10 minutes')
                from public.media_originals
                """
            ).fetchone()
        )
        (facts.cleanup_failed_day,) = conn.execute(
            """
            select count(*) from public.media_cleanup_actions
            where status = 'failed' and created_at > now() - interval '1 day'
            """
        ).fetchone()
        snapshot = conn.execute(
            """
            select stale_uploads, stale_owed_bytes, active_owed_bytes
            from public.media_capacity where id = 1
            """
        ).fetchone()
    if snapshot:
        facts.stale_uploads, facts.stale_owed_bytes, facts.active_owed_bytes = snapshot
    return facts


def heartbeat_facts(database: Database) -> Facts:
    """For the watchdog: how long since the worker last wrote its snapshot."""
    with database.anonymous() as conn:
        row = conn.execute(
            "select extract(epoch from now() - sampled_at) / 60 "
            "from public.media_capacity where id = 1"
        ).fetchone()
    # The snapshot's time is set a minute early: see Worker.capacity.
    minutes = max(0.0, float(row[0]) - 1) if row else None
    # Never reported at all: infinitely late.
    return Facts(heartbeat_minutes=minutes if minutes is not None else float("inf"))


class Mailer:
    """Sends one email over SMTP, with TLS. Never logs the password."""

    def __init__(self, s: AlertSettings, smtp=smtplib) -> None:
        self.s = s
        self.smtp = smtp

    def send(self, subject: str, body: str) -> None:
        s = self.s
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = s.email_from or s.smtp_username or "veloraug-alerts"
        message["To"] = ", ".join(s.recipients)
        message.set_content(body)
        context = ssl.create_default_context()
        if s.smtp_ssl:
            client = self.smtp.SMTP_SSL(
                s.smtp_host, s.smtp_port, timeout=30, context=context
            )
        else:
            client = self.smtp.SMTP(s.smtp_host, s.smtp_port, timeout=30)
        with client:
            if not s.smtp_ssl:
                client.starttls(context=context)
            if s.smtp_username and s.smtp_password:
                client.login(s.smtp_username, s.smtp_password.get_secret_value())
            client.send_message(message)


class Alerts:
    """Compares what fires with media_alerts, and emails what changed."""

    def __init__(
        self,
        database: Database,
        settings: AlertSettings,
        source: str,
        keys: set[str] | None = None,
        mailer: Mailer | None = None,
    ) -> None:
        self.database = database
        self.settings = settings
        # Which keys this checker owns, so the worker and the watchdog never
        # resolve each other's alerts.
        self.source = source
        self.keys = keys
        self.mailer = mailer or (Mailer(settings) if settings.email_ready else None)

    def check(self, firing: list[Alert]) -> list[str]:
        """Records what fires, and sends one email for whatever is due:
        alerts that started (or whose first email never went), reminders
        every repeat_hours, and alerts that cleared. Answers the lines
        delivered, for tests and logs. Without a mailer, logging counts as
        delivery, so the log isn't repeated every minute."""
        now_firing = {
            a.key: a for a in firing if self.keys is None or a.key in self.keys
        }
        repeat = int(self.settings.repeat_hours * 3600)
        with self.database.anonymous() as conn:
            stored = {
                key: (was_firing, never, due)
                for key, was_firing, never, due in conn.execute(
                    """
                    select key, firing, last_notified_at is null,
                           last_notified_at < now() - make_interval(secs => %s)
                    from public.media_alerts where source = %s
                    """,
                    (repeat, self.source),
                )
            }
        started, reminders = [], []
        for key, alert in now_firing.items():
            was_firing, never, due = stored.get(key, (False, True, False))
            if not was_firing or never:
                started.append(alert)
            elif due:
                reminders.append(alert)
        cleared = [k for k, (f, *_) in stored.items() if f and k not in now_firing]
        lines = [f"FIRING [{a.severity}] {a.summary}" for a in started]
        lines += [f"STILL  [{a.severity}] {a.summary}" for a in reminders]
        lines += [f"CLEARED {key}" for key in cleared]
        delivered = bool(lines) and self._send(started, reminders, cleared, lines)
        told = {a.key for a in [*started, *reminders]} if delivered else set()
        with self.database.anonymous() as conn:
            for alert in now_firing.values():
                conn.execute(
                    """
                    insert into public.media_alerts
                      (key, source, severity, firing, summary, first_seen_at,
                       last_change_at, last_notified_at)
                    values (%(key)s, %(source)s, %(severity)s, true, %(summary)s,
                            now(), now(), case when %(told)s then now() end)
                    on conflict (key) do update set
                      severity = excluded.severity,
                      summary = excluded.summary,
                      firing = true,
                      first_seen_at = case when media_alerts.firing
                        then media_alerts.first_seen_at else now() end,
                      last_change_at = case when media_alerts.firing
                        then media_alerts.last_change_at else now() end,
                      last_notified_at = case
                        when %(told)s then now()
                        when not media_alerts.firing then null
                        else media_alerts.last_notified_at end
                    """,
                    {
                        "key": alert.key,
                        "source": self.source,
                        "severity": alert.severity,
                        "summary": alert.summary[:300],
                        "told": alert.key in told,
                    },
                )
            if cleared and delivered:
                # Kept firing until its "cleared" email goes, so it is sent.
                conn.execute(
                    """
                    update public.media_alerts
                    set firing = false, last_change_at = now()
                    where key = any(%s) and source = %s
                    """,
                    (cleared, self.source),
                )
        return lines if delivered else []

    def _send(self, started, reminders, cleared, lines) -> bool:
        for line in lines:
            audit.event("media.alert", level=logging.WARNING)
            logger.warning("alert: %s", line)
        if self.mailer is None:
            return True
        worst = (
            "critical"
            if any(a.severity == "critical" for a in [*started, *reminders])
            else "warning"
        )
        first = started or reminders
        subject = (
            f"[VeloraUG {worst}] {first[0].summary}"
            + (f" (+{len(lines) - 1} more)" if len(lines) > 1 else "")
            if first
            else f"[VeloraUG] Cleared: {', '.join(cleared)}"
        )
        body = ["VeloraUG media storage alerts.", ""]
        for title, group in (("Started", started), ("Still firing", reminders)):
            if group:
                body.append(f"{title}:")
                for alert in group:
                    body += [
                        f"- [{alert.severity}] {alert.summary}",
                        f"  {alert.detail}" if alert.detail else "",
                        f"  What to do: {alert.action}" if alert.action else "",
                    ]
                body.append("")
        if cleared:
            body += ["Cleared:", *[f"- {key}" for key in cleared], ""]
        body.append(f"Runbook: {RUNBOOK}")
        try:
            self.mailer.send(subject[:200], "\n".join(b for b in body if b is not None))
        except (OSError, smtplib.SMTPException) as error:
            # Tried again at the next check. The reason only: never settings.
            logger.warning("alert email not sent: %s", type(error).__name__)
            return False
        return True


def watchdog(stop: threading.Event | None = None) -> None:
    """Checks the worker's heartbeat every minute, and emails if it stops."""
    from app.media_hooks import MediaSettings

    stop = stop or threading.Event()
    settings = AlertSettings()
    media = MediaSettings()
    database = Database(media.database_url.get_secret_value(), max_size=1)
    database.open()
    checker = Alerts(database, settings, "watchdog", keys={"worker_heartbeat"})
    logger.info(
        "media watchdog started; email %s",
        "on" if settings.email_ready else "off (alerts are logged only)",
    )
    try:
        while not stop.is_set():
            try:
                checker.check(evaluate(heartbeat_facts(database), settings))
            except DatabaseUnavailable:
                logger.warning("watchdog: database unavailable")
            stop.wait(60)
    finally:
        database.close()


def main(argv: list[str]) -> int:
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(levelname)s:     %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    audit.configure_logging()
    if argv[:1] == ["watchdog"]:
        import signal

        stop = threading.Event()
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
        watchdog(stop)
        return 0
    if argv[:1] == ["test-email"]:
        settings = AlertSettings()
        if not settings.email_ready:
            print("Set VELORAUG_ALERT_SMTP_HOST and VELORAUG_ALERT_EMAIL_TO first.")
            return 1
        Mailer(settings).send(
            "[VeloraUG] Test alert",
            "This is a test of VeloraUG's storage alerts. Nothing is wrong.",
        )
        print(f"sent to {len(settings.recipients)} address(es)")
        return 0
    print("usage: python -m app.media_alerts (watchdog | test-email)")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


__all__ = ["Alert", "Alerts", "Facts", "Mailer", "evaluate", "gather"]
