from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

from app.services.dashboard_metrics import Period, calculate_metrics

if TYPE_CHECKING:
    from app.services.admin_contracts import JsonObject


def test_period_currency_sources_and_order_states_remain_distinct() -> None:
    period = Period(date(2026, 1, 1), date(2026, 1, 31))
    quotes: tuple[JsonObject, ...] = (
        {
            "business_date": "2026-01-01",
            "currency_code": "COP",
            "sale_total": "10.20",
            "estimated_profit": "2.10",
            "source": "synthetic_demo",
        },
        {
            "business_date": "2026-01-31",
            "currency_code": "USD",
            "sale_total": "3.40",
            "estimated_profit": None,
        },
        {"business_date": "2026-02-01", "currency_code": "COP", "sale_total": "100"},
    )
    orders: tuple[JsonObject, ...] = (
        {
            "created_at": "2026-01-31T23:59:59Z",
            "currency_code": "COP",
            "total": "5",
            "status": "confirmed",
        },
        {
            "created_at": "2026-01-01T00:00:00Z",
            "currency_code": "COP",
            "total": "7",
            "status": "delivered",
        },
        {
            "created_at": "2026-01-15T00:00:00Z",
            "currency_code": "COP",
            "total": "50",
            "status": "cancelled",
        },
    )
    result = calculate_metrics(quotes, orders, period)
    assert {(p.metric, p.currency, p.source, p.amount) for p in result.points} == {
        ("quoted", "COP", "synthetic_demo", Decimal("10.20")),
        ("quoted", "USD", "No informada", Decimal("3.40")),
        ("profit", "COP", "synthetic_demo", Decimal("2.10")),
        ("active", "COP", "No informada", Decimal(5)),
        ("delivered", "COP", "No informada", Decimal(7)),
    }
    assert result.missing_profit == 1
    assert result.statuses == (
        ("cancelled", "No informada", 1),
        ("confirmed", "No informada", 1),
        ("delivered", "No informada", 1),
    )


def test_invalid_fields_are_excluded_and_never_substituted_with_zero() -> None:
    period = Period(date(2026, 1, 1), date(2026, 1, 31))
    quotes: tuple[JsonObject, ...] = (
        {"business_date": "bad", "currency_code": "COP", "sale_total": "1"},
        {
            "business_date": "2026-01-01",
            "currency_code": "",
            "sale_total": "5",
            "estimated_profit": "NaN",
        },
        {"business_date": "2026-01-02", "currency_code": "USD", "sale_total": None},
    )
    orders: tuple[JsonObject, ...] = (
        {
            "created_at": "2026-01-01T00:00:00",
            "status": "confirmed",
            "total": "5",
            "currency_code": "COP",
        },
        {
            "created_at": "2026-01-01T00:00:00Z",
            "status": "unknown",
            "total": "5",
            "currency_code": "COP",
        },
    )
    result = calculate_metrics(quotes, orders, period)
    assert result.points == ()
    assert (
        result.invalid_dates,
        result.invalid_amounts,
        result.invalid_statuses,
        result.missing_profit,
    ) == (2, 3, 3, 1)


def test_amounts_are_grouped_by_status_without_filling_missing_values() -> None:
    period = Period(date(2026, 1, 1), date(2026, 1, 1))
    quotes: tuple[JsonObject, ...] = (
        {
            "business_date": "2026-01-01",
            "status": "quoted",
            "currency_code": "COP",
            "sale_total": "0",
            "source": "synthetic_demo",
        },
        {
            "business_date": "2026-01-01",
            "status": "accepted",
            "currency_code": "COP",
            "sale_total": "4",
            "source": "synthetic_demo",
        },
        {
            "business_date": "2026-01-01",
            "status": "quoted",
            "currency_code": "COP",
            "sale_total": None,
            "source": "synthetic_demo",
        },
    )
    result = calculate_metrics(quotes, (), period)
    assert {(p.status, p.amount) for p in result.points} == {
        ("quoted", Decimal(0)),
        ("accepted", Decimal(4)),
    }
    assert result.quote_statuses == (
        ("accepted", "synthetic_demo", 1),
        ("quoted", "synthetic_demo", 2),
    )
    assert result.invalid_amounts == 1
