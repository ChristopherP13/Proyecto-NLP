from __future__ import annotations

import re
import zlib
from typing import TYPE_CHECKING

from app.services.reports import customer_quote_pdf, profitability_pdf

if TYPE_CHECKING:
    from app.services.n8n_client import JsonObject


def test_public_pdf_excludes_internal_values_and_internal_pdf_includes_them() -> None:
    quote = {
        "quote_id": "COT-1",
        "currency_code": "COP",
        "sale_total": "250000",
        "internal_cost_total": "137000",
        "estimated_profit": "113000",
        "estimated_margin": "0.452",
        "private_note": "SECRET-PRIVATE",
    }
    lines: list[JsonObject] = [
        {
            "product_id": "BICI-1",
            "product_name": "Bicicleta “urbana”",
            "quantity": 1,
            "supplier_id": "PRIV-SUP-1",
            "source": {"supplier_id": "NESTED-PRIVATE"},
        }
    ]
    public = customer_quote_pdf(quote, lines)
    internal = profitability_pdf(quote, lines)
    pattern: re.Pattern[bytes] = re.compile(
        rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL
    )
    public_text = b"".join(
        zlib.decompress(match.group(1)) for match in pattern.finditer(public)
    )
    internal_text = b"".join(
        zlib.decompress(match.group(1)) for match in pattern.finditer(internal)
    )

    assert b"COT-1" in public_text
    assert b"250000" in public_text
    assert "Bicicleta “urbana”".encode("cp1252") in public_text
    for private in (
        b"137000",
        b"113000",
        b"0.452",
        b"PRIV-SUP-1",
        b"SECRET-PRIVATE",
        b"NESTED-PRIVATE",
    ):
        assert private not in public_text
    for authorized in (b"137000", b"113000", b"0.452", b"PRIV-SUP-1"):
        assert authorized in internal_text
