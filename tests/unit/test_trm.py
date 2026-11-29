"""Tests for the official TRM read boundary and TTL cache."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx2
import pytest
from app.services.trm_cache import TrmService, TrmUnavailableError
from pydantic import ValidationError
from scripts.verification.check_trm import VerificationError, fetch_rate

RECORD = (
    b'[{"valor":"3630.89","unidad":"COP",'
    b'"vigenciadesde":"2026-11-26T00:00:00.000",'
    b'"vigenciahasta":"2026-11-27T00:00:00.000"}]'
)


@pytest.mark.parametrize("day", [date(2026, 11, 26), date(2026, 11, 27)])
def test_inclusive_boundaries(day: date) -> None:
    def respond(request: httpx2.Request) -> httpx2.Response:
        assert "vigenciadesde" in request.url.params["$where"]
        assert "vigenciahasta" in request.url.params["$where"]
        return httpx2.Response(200, content=RECORD)

    with httpx2.Client(transport=httpx2.MockTransport(respond)) as client:
        rate, _ = fetch_rate(client, day)
    assert rate.valor == Decimal("3630.89")


@pytest.mark.parametrize("day", [date(2026, 11, 25), date(2026, 11, 28)])
def test_outside_period_is_rejected(day: date) -> None:
    transport = httpx2.MockTransport(
        lambda request: httpx2.Response(200, content=RECORD)
    )
    with httpx2.Client(transport=transport) as client, pytest.raises(VerificationError):
        _ = fetch_rate(client, day)


@pytest.mark.parametrize(
    "payload",
    [
        b"[]",
        RECORD.replace(b'"COP"', b'"USD"'),
        RECORD.replace(b'"3630.89"', b'"0"'),
        RECORD.replace(b'"vigenciahasta":', b'"missing":'),
    ],
)
def test_rejects_invalid_response(payload: bytes) -> None:
    transport = httpx2.MockTransport(
        lambda request: httpx2.Response(200, content=payload)
    )
    with (
        httpx2.Client(transport=transport) as client,
        pytest.raises((VerificationError, ValidationError)),
    ):
        _ = fetch_rate(client, date(2026, 11, 27))


def test_trm_service_caches_within_ttl_and_refetches_when_expired() -> None:
    calls = 0
    now = [datetime(2026, 11, 26, 14, 0, 0, tzinfo=UTC)]

    def respond(request: httpx2.Request) -> httpx2.Response:
        _ = request
        nonlocal calls
        calls += 1
        return httpx2.Response(200, content=RECORD)

    with TrmService(
        transport=httpx2.MockTransport(respond),
        clock=lambda: now[0],
    ) as service:
        first = service.get_rate(date(2026, 11, 26), ttl_seconds=600)
        now[0] += timedelta(minutes=5)
        second = service.get_rate(date(2026, 11, 26), ttl_seconds=600)
        assert calls == 1
        assert second == first
        snapshot = second.to_optimizer_snapshot()
        assert snapshot.pair == "USD/COP"
        assert snapshot.value == Decimal("3630.89")
        assert snapshot.is_valid_for(date(2026, 11, 26))

        now[0] += timedelta(minutes=6)
        third = service.get_rate(date(2026, 11, 26), ttl_seconds=600)
        assert calls == 2
        assert third.retrieved_at == now[0]


def test_trm_service_caps_ttl_at_validity_end_and_fails_closed_when_expired() -> None:
    should_fail = [False]
    # 2026-11-27 23:45 Bogota == 2026-11-28 04:45 UTC (15 min before day end)
    now = [datetime(2026, 11, 28, 4, 45, 0, tzinfo=UTC)]

    def respond(request: httpx2.Request) -> httpx2.Response:
        if should_fail[0]:
            msg = "network down"
            raise httpx2.ConnectError(msg, request=request)
        return httpx2.Response(200, content=RECORD)

    with TrmService(
        transport=httpx2.MockTransport(respond),
        clock=lambda: now[0],
    ) as service:
        entry = service.get_rate(date(2026, 11, 27), ttl_seconds=3600)
        assert entry.expires_at == datetime(2026, 11, 28, 5, 0, 0, tzinfo=UTC)

        should_fail[0] = True
        now[0] = datetime(2026, 11, 28, 5, 1, 0, tzinfo=UTC)
        with pytest.raises(TrmUnavailableError):
            _ = service.get_rate(date(2026, 11, 27), ttl_seconds=3600)
