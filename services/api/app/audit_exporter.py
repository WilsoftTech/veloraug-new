"""Deliver committed audit events to an independent HTTPS sink."""

import logging
import time
from datetime import UTC, datetime
from urllib.parse import unquote, urlsplit

import httpx2
import psycopg
from psycopg.rows import dict_row
from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app import audit

BATCH_SIZE = 100


class ExportSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="VELORAUG_AUDIT_", hide_input_in_errors=True
    )
    database_url: SecretStr
    sink_url: str
    sink_token: SecretStr

    @field_validator("database_url")
    @classmethod
    def reader_only(cls, value: SecretStr) -> SecretStr:
        parsed = urlsplit(value.get_secret_value())
        if (
            parsed.scheme not in ("postgresql", "postgres")
            or unquote(parsed.username or "") != "veloraug_audit_reader"
            or not parsed.hostname
        ):
            raise ValueError("Audit export requires the dedicated database reader")
        return value

    @field_validator("sink_url")
    @classmethod
    def require_https(cls, value: str) -> str:
        parts = urlsplit(value)
        if parts.scheme != "https" or not parts.hostname or parts.username is not None:
            raise ValueError("Audit sink must use HTTPS and separate credentials")
        if parts.query or parts.fragment:
            raise ValueError("Audit sink URL cannot contain query or fragment data")
        return value


def deliver(conn, client, sink_url: str) -> int:
    """Mark an event delivered only after the receiver acknowledges durable storage."""
    rows = conn.execute(
        """
        select e.* from public.security_events e
        where not exists (
          select 1 from public.security_event_deliveries d where d.event_id = e.id
        )
        order by e.occurred_at, e.id limit %s
        """,
        (BATCH_SIZE,),
    ).fetchall()
    for row in rows:
        event_id = str(row["id"])
        data = {
            **row,
            "id": event_id,
            "occurred_at": row["occurred_at"].isoformat(),
            "actor_id": str(row["actor_id"]) if row["actor_id"] else None,
            "target_id": str(row["target_id"]) if row["target_id"] else None,
        }
        response = client.post(
            sink_url, json=data, headers={"Idempotency-Key": event_id}
        )
        response.raise_for_status()
        conn.execute(
            "insert into public.security_event_deliveries (event_id) values (%s) "
            "on conflict (event_id) do nothing",
            (row["id"],),
        )
    if rows:
        lag = int((datetime.now(UTC) - rows[0]["occurred_at"]).total_seconds())
        audit.event("audit.export_delivered", count=len(rows), seconds=max(0, lag))
    return len(rows)


def main() -> None:
    audit.configure_logging()
    try:
        settings = ExportSettings()
    except ValueError:
        raise SystemExit("Audit exporter settings are invalid.") from None
    with httpx2.Client(
        headers={"Authorization": f"Bearer {settings.sink_token.get_secret_value()}"},
        timeout=10,
        follow_redirects=False,
        trust_env=False,
    ) as client:
        retry = 1
        while True:
            try:
                with psycopg.connect(
                    settings.database_url.get_secret_value(),
                    row_factory=dict_row,
                    autocommit=True,
                    connect_timeout=10,
                ) as conn:
                    while True:
                        count = deliver(conn, client, settings.sink_url)
                        retry = 1
                        if count < BATCH_SIZE:
                            time.sleep(5)
            except (psycopg.Error, httpx2.HTTPError):
                audit.event("audit.export_unavailable", level=logging.WARNING)
                time.sleep(retry)
                retry = min(60, retry * 2)


if __name__ == "__main__":
    main()
