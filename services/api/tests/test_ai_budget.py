"""AI search's budget: Phase 6 of docs/ai-search/.

The ledger tests need the local test Postgres (tests/db_support.py). Every
provider is MockEmbeddings: nothing is sent to OpenAI.
"""

# The owner fixture comes from test_admin; ruff reads each use of it as a
# parameter as redefining the import.
# ruff: noqa: F811

import io
import json
import logging
import threading
from contextlib import contextmanager
from datetime import date
from decimal import Decimal

import pytest

from app import ai_budget
from app.ai_budget import BudgetLedger, cost
from app.config import Settings
from app.db import Database, DatabaseUnavailable
from app.embeddings import Attempt, EmbeddingError, MockEmbeddings, UsageCounter
from app.main import create_app
from app.query_vectors import CircuitBreaker
from app.search import Searcher
from app.search_index import Indexer
from tests.db_support import needs_database
from tests.test_admin import owner  # noqa: F401
from tests.test_categories import clean_categories  # noqa: F401
from tests.test_search import DIMS, database, films  # noqa: F401

PRICE = 0.02
DAY = date(2026, 12, 11)


# --- Money ----


def test_cost_is_exact_and_rounds_up():
    assert cost(1_000_000, PRICE) == Decimal("0.02")
    assert cost(1, PRICE) == Decimal("0.00000002")
    assert cost(0, PRICE) == 0
    # 1 token at a price giving a fraction of a nano-dollar still counts.
    assert cost(1, 0.0001) == Decimal("0.000000001")


# --- The ledger ----


@pytest.fixture
def ledger_db(owner, database):
    owner.execute("delete from public.ai_usage_days")
    yield database
    owner.execute("delete from public.ai_usage_days")


def ledger(db, *, daily=0.25, monthly=5.0, day=DAY, **options) -> BudgetLedger:
    return BudgetLedger(
        db,
        daily_usd=daily,
        monthly_usd=monthly,
        price_per_mtok_usd=PRICE,
        today=lambda: day,
        **options,
    )


def row(owner, day=DAY):
    return owner.execute(
        "select query_requests, query_tokens, document_requests, document_tokens, "
        "failures, cost_usd from public.ai_usage_days where day = %s",
        (day,),
    ).fetchone()


def attempt(purpose="query", estimated=10, tokens=10, error=None) -> Attempt:
    return Attempt(
        purpose=purpose,
        model="m",
        inputs=1,
        estimated_tokens=estimated,
        tokens=tokens,
        seconds=0.1,
        error=error,
    )


@needs_database
def test_a_request_is_reserved_then_corrected_to_what_was_billed(owner, ledger_db):
    meter = ledger(ledger_db)
    meter.allow("query", 100)
    assert row(owner)[5] == cost(100, PRICE)
    meter.record(attempt(estimated=100, tokens=7))
    assert row(owner) == (1, 7, 0, 0, 0, cost(7, PRICE))


@needs_database
def test_indexing_is_counted_apart_from_searches(owner, ledger_db):
    meter = ledger(ledger_db)
    meter.allow("documents", 500)
    meter.record(attempt("documents", estimated=500, tokens=480))
    assert row(owner) == (0, 0, 1, 480, 0, cost(480, PRICE))


@needs_database
def test_a_failed_request_is_refunded_and_counted(owner, ledger_db):
    meter = ledger(ledger_db)
    meter.allow("query", 100)
    meter.record(attempt(estimated=100, tokens=0, error="timeout"))
    assert row(owner) == (1, 0, 0, 0, 1, Decimal(0))


@needs_database
def test_the_daily_limit_refuses_before_sending(owner, ledger_db):
    # Each text is estimated at 1,250 tokens and billed (by the mock) 1,000:
    # USD 0.00002. After two, USD 0.00004 is spent, and a third reservation
    # of USD 0.000025 doesn't fit under 0.00005.
    meter = ledger(ledger_db, daily=0.00005)
    mock = MockEmbeddings(meter=meter)
    text = "word " * 1000
    mock.embed_query(text)
    mock.embed_query(text)
    assert row(owner)[5] == Decimal("0.00004")
    with pytest.raises(EmbeddingError) as refused:
        mock.embed_query(text)
    assert refused.value.code == "budget"
    assert len(mock.calls) == 2  # the third was never sent


@needs_database
def test_the_monthly_limit_counts_this_months_earlier_days_only(owner, ledger_db):
    owner.execute(
        "insert into public.ai_usage_days (day, cost_usd) values "
        "('2026-12-01', 4.9999), ('2026-11-30', 100)"
    )
    meter = ledger(ledger_db, monthly=5.0)
    meter.allow("query", 4000)  # USD 0.00002: fits
    with pytest.raises(EmbeddingError):
        meter.allow("query", 4_000_000)  # USD 0.08: doesn't


@needs_database
def test_a_new_day_has_a_new_daily_budget(owner, ledger_db):
    spent = ledger(ledger_db, daily=0.00002)
    spent.allow("query", 1000)
    with pytest.raises(EmbeddingError):
        spent.allow("query", 1000)
    ledger(ledger_db, daily=0.00002, day=date(2026, 12, 12)).allow("query", 1000)


@needs_database
def test_a_zero_budget_sends_nothing(owner, ledger_db):
    with pytest.raises(EmbeddingError):
        ledger(ledger_db, daily=0, monthly=0).allow("query", 1)


@needs_database
def test_concurrent_reservations_never_overspend(owner, ledger_db, app_url):
    """Twenty threads, each with its own connection, race for room for
    exactly seven requests."""
    pool = Database(app_url, max_size=10)
    pool.open()
    meter = ledger(pool, daily=cost(1000, PRICE) * 7)
    allowed, refused = [], []
    lock = threading.Lock()
    start = threading.Barrier(20)

    def reserve():
        start.wait()
        try:
            meter.allow("query", 1000)
            with lock:
                allowed.append(1)
        except EmbeddingError:
            with lock:
                refused.append(1)

    threads = [threading.Thread(target=reserve) for _ in range(20)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(30)
    pool.close()
    assert (len(allowed), len(refused)) == (7, 13)
    assert row(owner)[5] == cost(1000, PRICE) * 7


class Unreachable:
    @contextmanager
    def anonymous(self):
        raise DatabaseUnavailable("OperationalError")
        yield


def test_an_unreachable_ledger_sends_nothing():
    meter = ledger(Unreachable())
    with pytest.raises(EmbeddingError) as refused:
        meter.allow("query", 10)
    assert refused.value.code == "budget"
    meter.record(attempt())  # logged, never raised


@needs_database
def test_the_process_counter_still_counts(owner, ledger_db):
    counter = UsageCounter(PRICE)
    meter = ledger(ledger_db, also=counter)
    meter.allow("query", 10)
    meter.record(attempt(tokens=9))
    assert counter.totals()["query.tokens"] == 9


# --- Events ----


def events(caplog, name):
    return [
        json.loads(r.message)
        for r in caplog.records
        if r.name == "veloraug.audit" and f'"event":"{name}"' in r.message
    ]


@needs_database
def test_exhaustion_is_logged_once_a_day(owner, ledger_db, caplog):
    caplog.set_level(logging.INFO, logger="veloraug.audit")
    meter = ledger(ledger_db, daily=0.00002)
    meter.allow("query", 1000)
    for _ in range(3):
        with pytest.raises(EmbeddingError):
            meter.allow("query", 1000)
    found = events(caplog, "ai_budget.exhausted")
    assert len(found) == 1
    assert found[0]["reason"] == "daily_budget" and found[0]["percent"] == 100


@needs_database
def test_eighty_percent_gives_one_warning(owner, ledger_db, caplog):
    caplog.set_level(logging.INFO, logger="veloraug.audit")
    meter = ledger(ledger_db, daily=cost(1000, PRICE) * 10)
    for _ in range(7):
        meter.allow("query", 1000)
    assert events(caplog, "ai_budget.warning") == []
    for _ in range(3):
        meter.allow("query", 1000)
    found = events(caplog, "ai_budget.warning")
    assert [(e["reason"], e["percent"]) for e in found] == [("daily_budget", 80)]


# --- Search and the indexer ----


class Refusing:
    def allow(self, purpose, estimated_tokens):
        raise EmbeddingError("budget")

    def record(self, attempt):
        pass


def test_search_reports_a_spent_budget_and_falls_back(caplog):
    s = Searcher(MockEmbeddings(meter=Refusing()))
    found = s.lookup("prison escape")
    assert (found.vector, found.outcome) == (None, "budget")
    assert "Search fell back" not in caplog.text


def test_a_spent_budget_doesnt_open_or_close_the_circuit():
    breaker = CircuitBreaker()
    s = Searcher(MockEmbeddings(meter=Refusing()), breaker=breaker)
    for i in range(10):
        s.lookup(f"query number {i}")
    assert breaker.state == "closed"
    # Half open: the trial is handed back, and the circuit stays half open.
    for _ in range(5):
        breaker.failure()
    breaker._open_until = 0.0
    assert s.lookup("one more query").outcome == "budget"
    assert breaker.state == "half_open" and breaker.allow()


@needs_database
def test_a_spent_budget_stops_the_indexer(owner, ledger_db, films):
    owner.execute("delete from public.search_documents")
    meter = ledger(ledger_db, daily=0, monthly=0)
    report = Indexer(ledger_db, MockEmbeddings(dimensions=DIMS, meter=meter)).run_once()
    assert report.error == "budget" and report.embedded == 0
    errors = owner.execute(
        "select distinct last_error from public.search_documents"
    ).fetchall()
    assert errors == [("budget",)]


# --- The report ----


@needs_database
def test_the_report_shows_days_and_whats_left(owner, ledger_db):
    owner.execute(
        "insert into public.ai_usage_days (day, query_requests, query_tokens, "
        "document_requests, document_tokens, failures, cost_usd) values "
        "('2026-12-11', 40, 400, 1, 4000, 2, 0.000088), "
        "('2026-12-02', 10, 100, 0, 0, 0, 1.0), "
        "('2026-11-30', 5, 50, 0, 0, 0, 3.0)"
    )
    out = io.StringIO()
    ai_budget.report(
        ledger_db, daily_usd=0.25, monthly_usd=5.0, days=3, today=DAY, out=out
    )
    text = out.getvalue()
    assert "2026-12-11" in text and "2026-12-02" not in text
    assert "Today:       USD 0.000088 of 0.25" in text
    assert "This month:  USD 1.000088 of 5.00 (20.0%), USD 3.999912 left" in text


def test_the_report_needs_a_database_url():
    out = io.StringIO()
    assert ai_budget.main(["report"], settings=Settings(), out=out) == 2
    assert "VELORAUG_DATABASE_URL" in out.getvalue()


# --- In the API ----


def test_the_api_reserves_every_request_against_the_ledger():
    settings = Settings(semantic_search_enabled=True, openai_api_key="sk-test")
    app = create_app(settings, database=Database("postgresql://localhost/none"))
    assert isinstance(app.state.ai_budget, BudgetLedger)
    assert app.state.searcher.provider.meter is app.state.ai_budget
    assert app.state.ai_budget.also is app.state.ai_usage


def test_without_a_database_nothing_is_sent():
    settings = Settings(semantic_search_enabled=True, openai_api_key="sk-test")
    app = create_app(settings)
    assert app.state.ai_budget is None
    assert app.state.searcher.provider is None
