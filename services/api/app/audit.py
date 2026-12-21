"""Structured audit events for billing, devices, playback sessions and deletes.

One JSON line per event on the `veloraug.audit` logger. Events carry
VeloraUG's own IDs, plan IDs, amounts and times only: never an email, a
phone number, a token, a device secret, a grant, or Pesapal's keys.
"""

import json
import logging
from datetime import UTC, datetime
from uuid import UUID

from app import request_ids

logger = logging.getLogger("veloraug.audit")

# Only these fields are ever written, so a careless caller can't leak
# something else into the log.
ALLOWED = frozenset(
    {
        "payment_id",
        "user_id",
        "admin_id",
        "plan_id",
        "amount_ugx",
        "device_id",
        "session_id",
        "item_id",
        "edition_id",
        "vj_id",
        "voucher_id",
        "pass_id",
        "pass_starts_at",
        "reason",
        "count",
        "for_sale",
        "featured",
        "price_ugx",
        "seconds",
        "free_bytes",
        "total_bytes",
        "active_streams",
        "state",
        # AI search's budget: the share of a limit spent.
        "percent",
        # Search events (Phase 7 of docs/ai-search/). Never the query.
        "request_id",
        "search_mode",
        "outcome",
        "query_length",
        "results",
        "milliseconds",
        "embed_milliseconds",
        "offset",
    }
)
# An original's state, for the media worker's gauges. Nothing else passes.
SAFE_STATES = frozenset(
    {
        "uploading",
        "received",
        "checking",
        "refused",
        "converting",
        "publishing",
        "ready",
        "failed",
        "removing",
        "removed",
    }
)


def _plain(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def configure_logging() -> None:
    """Enable structured security events on the service's standard error stream."""
    if not any(
        getattr(handler, "veloraug_audit", False) for handler in logger.handlers
    ):
        handler = logging.StreamHandler()
        handler.veloraug_audit = True
        logger.addHandler(handler)
    logger.setLevel(logging.INFO)


NUMERIC = frozenset(
    {
        "amount_ugx",
        "count",
        "price_ugx",
        "seconds",
        "free_bytes",
        "total_bytes",
        "active_streams",
        "percent",
        "query_length",
        "results",
        "milliseconds",
        "embed_milliseconds",
        "offset",
    }
)
# How search answered: app.search's MODES, and "legacy" (AI search off).
SAFE_SEARCH_MODES = frozenset({"legacy", "lexical", "semantic", "hybrid"})
# Why a search did or didn't get a vector: app.search's OUTCOMES. A test
# keeps the two lists the same.
SAFE_OUTCOMES = frozenset(
    {
        "embedded",
        "cached",
        "shared",
        "failed",
        "budget",
        "circuit_open",
        "title",
        "personal",
        "short",
        "lexical",
    }
)
SAFE_PLANS = frozenset(
    {
        "day",
        "week",
        "month",
        "velora_start",
        "velora_flex",
        "velora_duo",
        "velora_prime",
        "velora_max",
        "velora_pro",
    }
)
SAFE_REASONS = frozenset(
    {
        # Which AI search budget: ai_budget.warning and ai_budget.exhausted.
        "daily_budget",
        "monthly_budget",
        "viewer",
        "admin",
        "user",
        "replaced",
        "removed",
        "signed_out",
        "idle",
        "pass_ended",
        "device_removed",
        "user_ended",
        "stream_limit",
        "conversion_failed",
        "missing_source",
        "probe_refused",
        "invalid_key",
        # Why the media folders can't be used: media_worker.storage_problem.
        "root_missing",
        "root_symlink",
        "marker_missing",
        "volume_mismatch",
        # Why an upload wasn't admitted: app/media_admission.py.
        "admission_paused",
        "capacity_stale",
        "storage_full",
        "storage_restricted",
        "too_many_uploads",
    }
)


def event(name: str, *, level: int = logging.INFO, **fields: object) -> dict:
    """Logs one event and answers what was logged, for tests."""
    record = {"event": name, "occurred_at": datetime.now(UTC).isoformat()}
    # The request being handled, if any: app/request_ids.py.
    fields.setdefault("request_id", request_ids.current())
    for key, value in fields.items():
        if key not in ALLOWED or value is None:
            continue
        if key == "reason" and (
            not isinstance(value, str) or value not in SAFE_REASONS
        ):
            continue
        if (
            key.endswith("_id")
            and key not in ("plan_id", "request_id")
            and not isinstance(value, UUID)
        ):
            continue
        if key == "plan_id" and (not isinstance(value, str) or value not in SAFE_PLANS):
            continue
        if key == "state" and (not isinstance(value, str) or value not in SAFE_STATES):
            continue
        if key == "request_id" and not request_ids.is_safe(value):
            continue
        if key == "search_mode" and value not in SAFE_SEARCH_MODES:
            continue
        if key == "outcome" and value not in SAFE_OUTCOMES:
            continue
        if key == "pass_starts_at" and not isinstance(value, datetime):
            continue
        if key in NUMERIC and (not isinstance(value, int) or isinstance(value, bool)):
            continue
        if key in ("for_sale", "featured") and not isinstance(value, bool):
            continue
        record[key] = _plain(value)
    logger.log(level, json.dumps(record, separators=(",", ":"), sort_keys=True))
    return record
