"""Tests for the official TRM read boundary."""

from datetime import date
from decimal import Decimal

import httpx2
import pytest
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
