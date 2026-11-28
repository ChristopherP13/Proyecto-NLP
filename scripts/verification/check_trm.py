#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx2[http2,brotli,zstd]==2.16.2", "pydantic>=2.12,<3"]
# ///
# --- How to run ---
# 1. Bootstrap project uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run: ./.tools/uv run --script scripts/verification/check_trm.py [--date YYYY-MM-DD]
# 3. Or run after setting executable permission: ./scripts/verification/check_trm.py
# ------------------
"""Read and verify an official Socrata TRM for a Colombian business date."""

from __future__ import annotations

import argparse
import json
import socket
import sys
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal  # noqa: TC003 - Pydantic resolves this annotation at runtime.
from pathlib import Path
from typing import Annotated, ClassVar, Final, Literal, override
from zoneinfo import ZoneInfo

import httpx2
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

SOURCE: Final = "https://www.datos.gov.co/resource/32sa-8pi3.json"
BOGOTA: Final = ZoneInfo("America/Bogota")


class Rate(BaseModel):
    """Fields supplied by the official dataset."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    valor: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    unidad: Literal["COP"]
    vigenciadesde: datetime
    vigenciahasta: datetime

    def covers(self, business_date: date) -> bool:
        """Interpret the official validity endpoints as inclusive calendar days."""
        return self.vigenciadesde.date() <= business_date <= self.vigenciahasta.date()


@dataclass(frozen=True, slots=True)
class VerificationError(Exception):
    """The endpoint did not provide exactly one applicable official rate."""

    business_date: date

    @override
    def __str__(self) -> str:
        """Return the business date that has no applicable official rate."""
        return f"No official TRM record covers {self.business_date}."


def fetch_rate(client: httpx2.Client, business_date: date) -> tuple[Rate, str]:
    """Request and parse one date-filtered record, retaining the raw response."""
    day = business_date.isoformat()
    response = client.get(
        SOURCE,
        params={
            "$where": (
                f"vigenciadesde <= '{day}T00:00:00' "
                f"AND vigenciahasta >= '{day}T00:00:00'"
            ),
            "$order": "vigenciadesde DESC",
            "$limit": "1",
        },
    )
    _ = response.raise_for_status()
    records = TypeAdapter(list[Rate]).validate_json(response.content)
    if len(records) != 1 or not records[0].covers(business_date):
        raise VerificationError(business_date)
    return records[0], response.text


class Arguments(argparse.Namespace):
    """Typed arguments for the verifier."""

    date: date = datetime.now(BOGOTA).date()


def main() -> int:
    """Query the endpoint and write a credential-free evidence file on success."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument(
        "--date", type=date.fromisoformat, default=datetime.now(BOGOTA).date()
    )
    args = parser.parse_args(namespace=Arguments())
    business_date: date = args.date
    transport = httpx2.HTTPTransport(
        http2=True,
        retries=3,
        limits=httpx2.Limits(
            max_connections=200, max_keepalive_connections=40, keepalive_expiry=30.0
        ),
        socket_options=[(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)],
    )
    timeout = httpx2.Timeout(connect=5.0, read=30.0, write=10.0, pool=10.0)

    def mark_request_start(request: httpx2.Request) -> None:
        request.extensions["trm_started_at"] = time.perf_counter()

    def report_response(response: httpx2.Response) -> None:
        started_at = response.request.extensions.get("trm_started_at")
        if isinstance(started_at, float):
            elapsed = time.perf_counter() - started_at
            print(
                f"TRM HTTP {response.status_code}",
                f"({response.http_version}, {elapsed:.3f}s)",
            )

    try:
        event_hooks = {"request": [mark_request_start], "response": [report_response]}
        with httpx2.Client(
            transport=transport,
            timeout=timeout,
            follow_redirects=True,
            event_hooks=event_hooks,
        ) as client:
            rate, raw = fetch_rate(client, business_date)
    except (httpx2.HTTPError, ValidationError, VerificationError) as error:
        print(
            f"TRM verification failed: {type(error).__name__}: {error}", file=sys.stderr
        )
        return 1
    retrieved = datetime.now(UTC)
    evidence = {
        "source": SOURCE,
        "business_date": business_date.isoformat(),
        "retrieved_at": retrieved.isoformat(),
        "response": json.loads(raw),
        "verification": {
            "status": "valid",
            "rate": str(rate.valor),
            "unit": rate.unidad,
            "valid_from": rate.vigenciadesde.isoformat(),
            "valid_to": rate.vigenciahasta.isoformat(),
        },
    }
    destination = (
        Path(__file__).resolve().parents[2]
        / "evidencias"
        / f"trm-muestra-{business_date.isoformat()}.json"
    )
    _ = destination.write_text(
        json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"TRM verified for {business_date}: {rate.valor} COP")
    print(f"Evidence: {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
