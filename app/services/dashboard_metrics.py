"""Date-bounded, currency-preserving aggregates of administrative read rows."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Final, Literal

if TYPE_CHECKING:
    from app.services.admin_contracts import JsonObject
    from app.services.response_security import JsonValue

type Metric = Literal["quoted", "profit", "active", "delivered"]
ACTIVE: Final = frozenset(
    {"confirmed", "preparing", "awaiting_supply", "ready_to_ship", "shipped"}
)
STATUSES: Final = ACTIVE | {"delivered", "cancelled"}
QUOTE_STATUSES: Final = frozenset(
    {"quoted", "accepted", "rejected", "expired", "superseded"}
)


@dataclass(frozen=True, slots=True)
class Period:
    """Inclusive calendar dates, with order timestamps interpreted in UTC."""

    start: date
    end: date


@dataclass(frozen=True, slots=True)
class Point:
    """One daily amount, with its declared currency and row source."""

    metric: Metric
    day: date
    currency: str
    source: str
    amount: Decimal
    status: str


@dataclass(frozen=True, slots=True)
class Metrics:
    """Observed points and counts, plus excluded or unavailable field counts."""

    points: tuple[Point, ...]
    statuses: tuple[tuple[str, str, int], ...]
    invalid_dates: int
    invalid_amounts: int
    invalid_statuses: int
    missing_profit: int
    quote_statuses: tuple[tuple[str, str, int], ...] = ()


def _date(value: JsonValue, *, timestamp: bool) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        if timestamp:
            parsed = datetime.fromisoformat(value)
            if parsed.utcoffset() != timedelta(0):
                return None
            return parsed.astimezone(UTC).date()
        return date.fromisoformat(value)
    except ValueError:
        return None


def _amount(value: JsonValue) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        return None
    return amount if amount.is_finite() else None


def _source(row: JsonObject) -> str:
    source = row.get("source")
    return source if isinstance(source, str) and source.strip() else "No informada"


def _entries(row: JsonObject, *, quotes: bool) -> tuple[tuple[Metric, JsonValue], ...]:
    if quotes:
        return (
            ("quoted", row.get("sale_total")),
            ("profit", row.get("estimated_profit")),
        )
    status = row.get("status")
    if not isinstance(status, str) or status not in STATUSES or status == "cancelled":
        return ()
    metric: Metric = "delivered" if status == "delivered" else "active"
    return ((metric, row.get("total")),)


def _calculate_resource(
    rows: tuple[JsonObject, ...], period: Period, *, quotes: bool
) -> Metrics:
    amounts: dict[tuple[Metric, date, str, str, str], Decimal] = defaultdict(Decimal)
    statuses: Counter[tuple[str, str]] = Counter()
    invalid_dates = invalid_amounts = invalid_statuses = missing_profit = 0
    for row in rows:
        day = _date(
            row.get("business_date" if quotes else "created_at"), timestamp=not quotes
        )
        if day is None:
            invalid_dates += 1
            continue
        if not period.start <= day <= period.end:
            continue
        source = _source(row)
        currency = row.get("currency_code")
        status = row.get("status")
        valid_statuses = QUOTE_STATUSES if quotes else STATUSES
        if not isinstance(status, str) or status not in valid_statuses:
            invalid_statuses += 1
            status = "No informado"
        else:
            statuses[status, source] += 1
        for metric, raw in _entries(row, quotes=quotes):
            if metric == "profit" and (raw is None or raw == ""):
                missing_profit += 1
                continue
            amount = _amount(raw)
            if amount is None or not isinstance(currency, str) or not currency.strip():
                invalid_amounts += 1
                continue
            amounts[metric, day, currency, source, status] += amount
    points = tuple(
        Point(metric, day, currency, source, amount, status)
        for (metric, day, currency, source, status), amount in sorted(amounts.items())
    )
    counts = tuple(
        (status, source, count) for (status, source), count in sorted(statuses.items())
    )
    return Metrics(
        points, counts, invalid_dates, invalid_amounts, invalid_statuses, missing_profit
    )


def calculate_metrics(
    quotes: tuple[JsonObject, ...], orders: tuple[JsonObject, ...], period: Period
) -> Metrics:
    """Aggregate only valid fields; missing profit is never derived or zero-filled."""
    quote_metrics = _calculate_resource(quotes, period, quotes=True)
    order_metrics = _calculate_resource(orders, period, quotes=False)
    return Metrics(
        points=quote_metrics.points + order_metrics.points,
        statuses=order_metrics.statuses,
        invalid_dates=quote_metrics.invalid_dates + order_metrics.invalid_dates,
        invalid_amounts=quote_metrics.invalid_amounts + order_metrics.invalid_amounts,
        invalid_statuses=(
            quote_metrics.invalid_statuses + order_metrics.invalid_statuses
        ),
        missing_profit=quote_metrics.missing_profit,
        quote_statuses=quote_metrics.statuses,
    )
