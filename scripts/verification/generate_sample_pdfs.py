#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["fpdf2==2.9.0"]
# ///

# --- How to run ---
# 1. Bootstrap project uv: bash scripts/setup/bootstrap_uv.sh
# 2. Run from repo root:
#      ./.tools/uv run python scripts/verification/generate_sample_pdfs.py
# ------------------

"""Generate deterministic synthetic_demo PDF samples for DOC-01 verification."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import TYPE_CHECKING

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.reports import (  # noqa: E402
    InternalReportExtras,
    customer_quote_pdf,
    profitability_pdf,
)

if TYPE_CHECKING:
    from app.services.n8n_client import JsonObject


def build_demo_fixture() -> tuple[JsonObject, list[JsonObject]]:
    """Return a credential-free synthetic_demo quote and detail fixture."""
    quote: JsonObject = {
        "quote_id": "COT-DEMO-001",
        "status": "accepted",
        "created_at": "2026-11-28T16:30:00+00:00",
        "business_date": "2026-11-28",
        "valid_until": "2026-11-30T23:59:59+00:00",
        "currency_code": "COP",
        "sale_total": "1480000",
        "tax_treatment": "Valor antes de impuestos",
        "public_terms": (
            "Vigencia 48 horas sobre disponibilidad verificada; "
            "entrega en Bogotá en 4 días hábiles."
        ),
        "estimated_delivery": "2026-12-03",
        "budget": "1600000",
        "internal_cost_total": "1040000",
        "estimated_profit": "440000",
        "estimated_margin": "0.2973",
        "trm_pair": "USD/COP",
        "trm_value": "3630.89",
        "trm_valid_from": "2026-11-28",
        "trm_valid_to": "2026-11-30",
        "trm_retrieved_at": "2026-11-28T16:15:00+00:00",
        "trm_source": "https://www.datos.gov.co/resource/32sa-8pi3.json",
        "source": "synthetic_demo",
        "private_note": "SECRET-PRIVATE-MARGIN-NOTE",
    }
    lines: list[JsonObject] = [
        {
            "product_id": "BK-M20B-38",
            "product_name": "Bicicleta de montaña Mountain-200 Negra 38",
            "quantity": 1,
            "sale_unit_price": "1480000",
            "sale_currency": "COP",
            "subtotal": "1480000",
            "lead_days": 4,
            "source": "synthetic_demo",
            "supplier_id": "SUP-DEMO-01",
            "offer_id": "OFF-DEMO-01",
            "source_unit_cost": "280.92",
            "source_currency": "USD",
            "internal_unit_cost_cop": "1019990",
            "source_record_id": "ProductID:775",
        }
    ]
    return quote, lines


def main() -> int:
    """Write public and internal DOC-01 sample PDFs under evidencias/."""
    quote, lines = build_demo_fixture()

    public_dir = REPO_ROOT / "evidencias" / "pdf-publico"
    internal_dir = REPO_ROOT / "evidencias" / "pdf-interno"
    public_dir.mkdir(parents=True, exist_ok=True)
    internal_dir.mkdir(parents=True, exist_ok=True)

    public_pdf = public_dir / "cotizacion-publica-demo.pdf"
    internal_pdf = internal_dir / "informe-interno-demo.pdf"

    extras = InternalReportExtras(
        justification=(
            "Se seleccionó la oferta sintética OFF-DEMO-01 por menor costo "
            "total convertido a TRM oficial (3630.89 COP/USD) cumpliendo margen "
            "mínimo del 22% y entrega dentro del plazo."
        ),
        constraints=(
            "Margen mínimo >= 0.22: cumple (0.2973).",
            "Presupuesto <= 1600000 COP: cumple (1480000 COP).",
            "Disponibilidad y MOQ (min_qty=1, stock=6): cumple.",
        ),
        alternatives=(
            ("OFF-DEMO-02 (SUP-DEMO-02): rechazada por lead_days=9 superior al plazo."),
        ),
    )
    _ = public_pdf.write_bytes(customer_quote_pdf(quote, lines))
    _ = internal_pdf.write_bytes(profitability_pdf(quote, lines, extras=extras))

    print(f"Generated public PDF: {public_pdf}")
    print(f"Generated internal PDF: {internal_pdf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
