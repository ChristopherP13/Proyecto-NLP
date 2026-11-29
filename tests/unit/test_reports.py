from __future__ import annotations

import re
import zlib
from pathlib import Path
from typing import TYPE_CHECKING

from app.services.reports import (
    InternalReportExtras,
    customer_quote_pdf,
    profitability_pdf,
)
from scripts.verification.generate_sample_pdfs import build_demo_fixture
from scripts.verification.inspect_pdfs import inspect_pdf

if TYPE_CHECKING:
    from app.services.n8n_client import JsonObject


def _decompress_pdf_streams(raw_pdf: bytes) -> bytes:
    pattern: re.Pattern[bytes] = re.compile(
        rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL
    )
    return b"".join(
        zlib.decompress(match.group(1)) for match in pattern.finditer(raw_pdf)
    )


def test_public_pdf_excludes_internal_values_and_internal_pdf_includes_them() -> None:
    quote = {
        "quote_id": "COT-1",
        "currency_code": "COP",
        "sale_total": "250000",
        "internal_cost_total": "137000",
        "estimated_profit": "113000",
        "estimated_margin": "0.452",
        "trm_value": "3630.89",
        "justification": "JUSTIFICATION-SECRET-INTERNAL",
        "private_note": "SECRET-PRIVATE",
    }
    lines: list[JsonObject] = [
        {
            "product_id": "BICI-1",
            "product_name": "Bicicleta “urbana”",
            "quantity": 1,
            "supplier_id": "PRIV-SUP-1",
            "source_unit_cost": "98000",
            "source": "synthetic_demo",
        }
    ]
    public = customer_quote_pdf(quote, lines)
    internal = profitability_pdf(
        quote,
        lines,
        extras=InternalReportExtras(
            constraints=("Margen >= 0.22: cumple",),
            alternatives=("ALT-PRIV-1: descartada",),
        ),
    )
    public_text = _decompress_pdf_streams(public)
    internal_text = _decompress_pdf_streams(internal)

    assert b"COT-1" in public_text
    assert b"250000" in public_text
    assert b"synthetic_demo" in public_text
    assert "Bicicleta “urbana”".encode("cp1252") in public_text
    for private in (
        b"137000",
        b"113000",
        b"0.452",
        b"3630.89",
        b"98000",
        b"PRIV-SUP-1",
        b"SECRET-PRIVATE",
        b"JUSTIFICATION-SECRET-INTERNAL",
    ):
        assert private not in public_text
    for authorized in (
        b"137000",
        b"113000",
        b"0.452",
        b"3630.89",
        b"PRIV-SUP-1",
        b"JUSTIFICATION-SECRET-INTERNAL",
        b"ALT-PRIV-1",
    ):
        assert authorized in internal_text


def test_inspect_pdf_renders_validates_and_catches_violations(tmp_path: Path) -> None:
    quote, lines = build_demo_fixture()
    public_pdf = tmp_path / "public.pdf"
    _ = public_pdf.write_bytes(customer_quote_pdf(quote, lines))

    passed_report = inspect_pdf(
        public_pdf,
        tmp_path / "renders-ok",
        max_pages=2,
        required_texts=("COT-DEMO-001", "no reserva inventario"),
        forbidden_texts=("SUP-DEMO-01", "3630.89", "SECRET-PRIVATE-MARGIN-NOTE"),
    )
    assert passed_report.passed is True
    assert passed_report.page_count >= 1
    assert len(passed_report.rendered_pages) == passed_report.page_count
    assert all(
        Path(p).is_file() and Path(p).stat().st_size > 0
        for p in passed_report.rendered_pages
    )

    forbidden_report = inspect_pdf(
        public_pdf,
        tmp_path / "renders-forbidden",
        forbidden_texts=("COT-DEMO-001",),
    )
    assert forbidden_report.passed is False
    assert forbidden_report.forbidden_hits == ("COT-DEMO-001",)

    max_pages_report = inspect_pdf(
        public_pdf,
        tmp_path / "renders-pages",
        max_pages=0,
    )
    assert max_pages_report.passed is False
    assert any("exceeds max 0" in item for item in max_pages_report.findings)
