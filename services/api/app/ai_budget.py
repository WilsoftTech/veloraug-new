"""What AI search may spend: Phase 6 of docs/ai-search/.

BudgetLedger is the embedding provider's Meter. Before each request to
OpenAI it reserves the request's estimated cost in public.ai_usage_days, in
one atomic UPDATE that succeeds only while today's total stays within
VELORAUG_AI_DAILY_BUDGET_USD and this month's within
VELORAUG_AI_MONTHLY_BUDGET_USD. If it can't, the request is refused before
it is sent: EmbeddingError("budget"). Search then answers without AI and the
indexer waits; nothing else changes.

After the request, the reservation is corrected to what OpenAI billed (its
own token count), and the day's counts of requests, tokens and failures are
added. A failed request is refunded: OpenAI doesn't bill it.

The ledger is in Postgres, not memory, so the API, the indexer's command
line and any later second process share one budget and none can overspend
it. Days are UTC days, as OpenAI's own usage pages count them. The ledger
holds counts and money only: never a query, a title, an account or a device.

If the ledger can't be reached, nothing is sent: an unknown budget is
treated as a spent one.

The command line prints the spending report:

    docker compose exec api python -m app.ai_budget report
"""

import argparse
import logging
import sys
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_CEILING, Decimal

import psycopg

from app import audit
from app.db import Database, DatabaseUnavailable
from app.embeddings import Attempt, EmbeddingError, Meter, Purpose

logger = logging.getLogger("veloraug.ai_budget")

# ai_usage_days.cost_usd is numeric(14, 9): costs are kept to the nano-dollar,
# rounded up, so even a one-token request counts.
NANO = Decimal("0.000000001")

# The share of a limit at which ai_budget.warning is logged, once a day.
WARN_AT = Decimal("0.8")

# purpose -> the ledger's column prefix.
COLUMNS = {"query": "query", "documents": "document"}


def cost(tokens: int, price_per_mtok_usd: float) -> Decimal:
    """USD for `tokens` input tokens, exactly, rounded up to the nano-dollar."""
    exact = Decimal(max(0, tokens)) * Decimal(str(price_per_mtok_usd)) / 1_000_000
    return exact.quantize(NANO, rounding=ROUND_CEILING)


def utc_today() -> date:
    return datetime.now(UTC).date()


def month_start(day: date) -> date:
    return day.replace(day=1)


_RESERVE = """
    update public.ai_usage_days u
    set cost_usd = u.cost_usd + %(cost)s, updated_at = now()
    where u.day = %(day)s
      and u.cost_usd + %(cost)s <= %(daily)s
      and u.cost_usd + %(cost)s + coalesce((
            select sum(o.cost_usd) from public.ai_usage_days o
            where o.day >= %(month)s and o.day < %(day)s), 0) <= %(monthly)s
    returning u.cost_usd, u.cost_usd + coalesce((
            select sum(o.cost_usd) from public.ai_usage_days o
            where o.day >= %(month)s and o.day < %(day)s), 0)
"""
# The row is locked by the UPDATE. Under READ COMMITTED a second process
# waiting on it re-checks the limit against the first one's new total, so
# two reservations can't both slip under a limit only one of them fits.

_SPENT = """
    select coalesce(sum(cost_usd) filter (where day = %(day)s), 0),
           coalesce(sum(cost_usd), 0)
    from public.ai_usage_days
    where day >= %(month)s and day <= %(day)s
"""


@dataclass(frozen=True)
class Spent:
    today: Decimal
    month: Decimal


class BudgetLedger:
    """The Meter that enforces the budget. Safe across threads: all its
    state that matters is in the database."""

    def __init__(
        self,
        database: Database,
        *,
        daily_usd: float,
        monthly_usd: float,
        price_per_mtok_usd: float,
        also: Meter | None = None,
        today: Callable[[], date] = utc_today,
    ) -> None:
        self.database = database
        self.daily = Decimal(str(daily_usd))
        self.monthly = Decimal(str(monthly_usd))
        self.price_per_mtok_usd = price_per_mtok_usd
        # Another meter told of everything too: the process's own counter.
        self.also = also
        self._today = today
        self._lock = threading.Lock()
        # (day, event, limit) already logged by this process.
        self._logged: set[tuple[date, str, str]] = set()

    def __repr__(self) -> str:
        return f"BudgetLedger(daily={self.daily}, monthly={self.monthly})"

    # Meter.

    def allow(self, purpose: Purpose, estimated_tokens: int) -> None:
        amount = cost(estimated_tokens, self.price_per_mtok_usd)
        day = self._today()
        params = {
            "day": day,
            "month": month_start(day),
            "cost": amount,
            "daily": self.daily,
            "monthly": self.monthly,
        }
        try:
            with self.database.anonymous() as conn:
                conn.execute(
                    "insert into public.ai_usage_days (day) values (%s) "
                    "on conflict (day) do nothing",
                    (day,),
                )
                row = conn.execute(_RESERVE, params).fetchone()
                if row is None:
                    spent = Spent(*conn.execute(_SPENT, params).fetchone())
        except (DatabaseUnavailable, psycopg.Error) as error:
            logger.warning(
                "AI budget: the ledger couldn't be read (%s); nothing is sent",
                type(error).__name__,
            )
            raise EmbeddingError("budget") from None
        if row is None:
            limit = "daily" if spent.today + amount > self.daily else "monthly"
            self._once(day, "ai_budget.exhausted", limit, logging.WARNING, spent)
            raise EmbeddingError("budget")
        today_total, month_total = row
        for limit, total, ceiling in (
            ("daily", today_total, self.daily),
            ("monthly", month_total, self.monthly),
        ):
            if ceiling > 0 and total >= ceiling * WARN_AT:
                self._once(
                    day,
                    "ai_budget.warning",
                    limit,
                    logging.WARNING,
                    Spent(today_total, month_total),
                )
        if self.also is not None:
            self.also.allow(purpose, estimated_tokens)

    def record(self, attempt: Attempt) -> None:
        """Corrects the reservation to what was billed, and counts."""
        prefix = COLUMNS[attempt.purpose]
        delta = cost(attempt.tokens, self.price_per_mtok_usd) - cost(
            attempt.estimated_tokens, self.price_per_mtok_usd
        )
        failed = 1 if attempt.error else 0
        try:
            with self.database.anonymous() as conn:
                conn.execute(
                    f"""
                    insert into public.ai_usage_days
                      (day, {prefix}_requests, {prefix}_tokens, failures, cost_usd)
                    values (%(day)s, 1, %(tokens)s, %(failed)s, greatest(%(delta)s, 0))
                    on conflict (day) do update set
                      {prefix}_requests = ai_usage_days.{prefix}_requests + 1,
                      {prefix}_tokens = ai_usage_days.{prefix}_tokens + %(tokens)s,
                      failures = ai_usage_days.failures + %(failed)s,
                      cost_usd = greatest(ai_usage_days.cost_usd + %(delta)s, 0),
                      updated_at = now()
                    """,
                    {
                        "day": self._today(),
                        "tokens": attempt.tokens,
                        "failed": failed,
                        "delta": delta,
                    },
                )
        except (DatabaseUnavailable, psycopg.Error) as error:
            # The answer is already in hand; losing it helps nobody. The
            # reservation stays, so the ledger errs on the side of spent.
            logger.warning(
                "AI budget: a request couldn't be recorded (%s)", type(error).__name__
            )
        if self.also is not None:
            self.also.record(attempt)

    # Reading.

    def spent(self) -> Spent:
        day = self._today()
        with self.database.anonymous() as conn:
            row = conn.execute(_SPENT, {"day": day, "month": month_start(day)})
            return Spent(*row.fetchone())

    def _once(self, day: date, name: str, limit: str, level: int, spent: Spent) -> None:
        """Logs `name` for `limit` once a day in this process."""
        with self._lock:
            key = (day, name, limit)
            if key in self._logged:
                return
            self._logged.add(key)
        ceiling = self.daily if limit == "daily" else self.monthly
        total = spent.today if limit == "daily" else spent.month
        percent = int(total * 100 / ceiling) if ceiling > 0 else 100
        audit.event(name, level=level, reason=f"{limit}_budget", percent=percent)


def make_ledger(
    settings, database: Database, also: Meter | None = None
) -> BudgetLedger:
    return BudgetLedger(
        database,
        daily_usd=settings.ai_daily_budget_usd,
        monthly_usd=settings.ai_monthly_budget_usd,
        price_per_mtok_usd=settings.openai_price_per_mtok_usd,
        also=also,
    )


# --- The report ---------------------------------------------------------------


@dataclass(frozen=True)
class Day:
    day: date
    query_requests: int
    query_tokens: int
    document_requests: int
    document_tokens: int
    failures: int
    cost_usd: Decimal


def read_days(conn: psycopg.Connection, since: date) -> list[Day]:
    rows = conn.execute(
        """
        select day, query_requests, query_tokens, document_requests,
               document_tokens, failures, cost_usd
        from public.ai_usage_days where day >= %s order by day desc
        """,
        (since,),
    ).fetchall()
    return [Day(*row) for row in rows]


def report(
    database: Database,
    *,
    daily_usd: float,
    monthly_usd: float,
    days: int = 31,
    today: date | None = None,
    out=sys.stdout,
) -> None:
    today = today or utc_today()
    since = min(today - timedelta(days=max(1, days) - 1), month_start(today))
    with database.anonymous() as conn:
        rows = read_days(conn, since)
    shown = [r for r in rows if r.day > today - timedelta(days=max(1, days))]
    print(
        f"{'Day (UTC)':<11} {'Searches':>9} {'Tokens':>9} {'Indexing':>9} "
        f"{'Tokens':>9} {'Failed':>7} {'USD':>12}",
        file=out,
    )
    for r in shown:
        print(
            f"{r.day.isoformat():<11} {r.query_requests:>9} {r.query_tokens:>9} "
            f"{r.document_requests:>9} {r.document_tokens:>9} {r.failures:>7} "
            f"{r.cost_usd:>12.6f}",
            file=out,
        )
    if not shown:
        print("(nothing spent)", file=out)
    today_cost = sum((r.cost_usd for r in rows if r.day == today), Decimal(0))
    month_cost = sum(
        (r.cost_usd for r in rows if month_start(today) <= r.day <= today), Decimal(0)
    )
    for label, spent, limit in (
        ("Today", today_cost, Decimal(str(daily_usd))),
        ("This month", month_cost, Decimal(str(monthly_usd))),
    ):
        left = max(limit - spent, Decimal(0))
        share = f"{spent / limit:.1%}" if limit > 0 else "limit 0: AI off"
        print(
            f"{label + ':':<12} USD {spent:.6f} of {limit:.2f} ({share}), "
            f"USD {left:.6f} left",
            file=out,
        )


def main(
    argv: Sequence[str] | None = None,
    *,
    settings=None,
    database: Database | None = None,
    out=sys.stdout,
) -> int:
    """0 when it worked, 2 when it couldn't start."""
    parser = argparse.ArgumentParser(
        prog="python -m app.ai_budget",
        description="What AI search has spent, and what is left. Free to run.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    shown = commands.add_parser("report", help="Spending by day, and the limits.")
    shown.add_argument(
        "--days", type=int, default=31, metavar="N", help="Days shown (31)."
    )
    args = parser.parse_args(argv)
    if settings is None:
        from app.config import Settings

        settings = Settings()
    owned = database is None
    if database is None:
        if settings.database_url is None:
            print("VELORAUG_DATABASE_URL isn't set.", file=out)
            return 2
        database = Database(settings.database_url.get_secret_value(), max_size=1)
        database.open()
    try:
        report(
            database,
            daily_usd=settings.ai_daily_budget_usd,
            monthly_usd=settings.ai_monthly_budget_usd,
            days=args.days,
            out=out,
        )
        return 0
    except DatabaseUnavailable as error:
        print(f"The database couldn't be reached: {error}", file=out)
        return 2
    finally:
        if owned:
            database.close()


if __name__ == "__main__":
    sys.exit(main())
