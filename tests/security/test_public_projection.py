"""Security tests for public allowlists, RBAC projection, and tool scoping."""

from __future__ import annotations

import json
import re
import zlib
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Final

import pytest
from app.services.optimizer import (
    CommercialPolicy,
    OptimizationRequest,
    ProductRecord,
    RankingWeights,
    SupplierOffer,
    SupplierRecord,
    evaluate_offers,
)
from app.services.reports import INTERNAL_LINE_FIELDS, INTERNAL_QUOTE_FIELDS
from app.services.users import allowed_resources, filter_row_for_role
from pydantic import TypeAdapter, ValidationError
from scripts.telegram.poller import (
    TelegramPublicQuoteDocument,
    render_public_quote_pdf,
)
from scripts.verification.inspect_pdfs import inspect_pdf

if TYPE_CHECKING:
    from app.services.admin_contracts import JsonObject

REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
_WORKFLOW_ADAPTER = TypeAdapter(dict[str, object])


def test_public_optimizer_projection_excludes_costs_suppliers_and_margins() -> None:
    products = [
        ProductRecord(
            product_id="AW-749",
            sku="BK-R93R-62",
            name="Road-150 Red, 62",
            category="Bicicletas",
            subcategory="Road Bikes",
            specs={},
            source="adventureworks_derived",
        )
    ]
    suppliers = [
        SupplierRecord(
            supplier_id="SUP-PRIVADO-99",
            name="Proveedor Privado",
            status="active",
        )
    ]
    offers = [
        SupplierOffer(
            offer_id="OFF-SEC-1",
            supplier_id="SUP-PRIVADO-99",
            product_id="AW-749",
            unit_cost=Decimal(450000),
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            max_qty=10,
            lead_days=3,
            warranty_months=12,
            availability=5,
            availability_source="synthetic_demo",
            reference_date=date(2026, 11, 29),
            valid_from=date(2026, 1, 1),
            valid_to=date(2026, 12, 31),
            source="synthetic_demo",
        )
    ]
    policy = CommercialPolicy(
        min_margin=Decimal("0.20"),
        discount_limit=Decimal("0.10"),
        logistics_cost_cop=Decimal(35000),
        weights=RankingWeights(
            price=Decimal("0.5"),
            lead_days=Decimal("0.3"),
            warranty=Decimal("0.2"),
        ),
        require_sufficient_stock=True,
    )
    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=2,
            business_date=date(2026, 11, 29),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=policy,
    )
    assert result.status == "viable"
    assert result.public_projection is not None
    public_dump = result.public_projection.model_dump(mode="json")
    serialized = json.dumps(public_dump)
    for forbidden in (
        "SUP-PRIVADO-99",
        "Proveedor Privado",
        "supplier_id",
        "unit_cost",
        "450000",
        "estimated_margin",
        "estimated_profit",
    ):
        assert forbidden not in serialized


def test_role_projection_strips_private_fields_outside_admin() -> None:
    sample_row: JsonObject = {
        "order_id": "ORD-1",
        "supplier_id": "SUP-PRIVADO-1",
        "unit_cost": "1200000",
        "estimated_profit": "300000",
        "estimated_margin": "0.25",
        "contacto": "privado@proveedor.example",
        "status": "confirmed",
    }
    assert "suppliers" in allowed_resources("admin")
    assert "suppliers" not in allowed_resources("operator")
    assert "orders" not in allowed_resources("viewer")

    for role in ("operator", "viewer"):
        filtered = filter_row_for_role(sample_row, role)
        assert filtered == {"order_id": "ORD-1", "status": "confirmed"}


def test_telegram_workflow_restricts_public_tools_and_enforces_customer_filter() -> (
    None
):
    tg_path = REPOSITORY_ROOT / "n8n/workflows/telegram-customer.json"
    raw_text = tg_path.read_text(encoding="utf-8")
    doc = _WORKFLOW_ADAPTER.validate_json(raw_text)
    nodes = TypeAdapter(list[dict[str, object]]).validate_python(doc["nodes"])
    tool_names = [
        str(node["name"]) for node in nodes if str(node["type"]).endswith("Tool")
    ]
    assert "Leer_Proveedores_Sheets" not in tool_names
    assert "Leer_Ofertas_Sheets" not in tool_names
    assert "Leer_Catálogo_Público" in tool_names
    assert "Consultar_TRM_Pública" in tool_names
    assert "PROHIBIDO revelar costos internos" in raw_text

    writer_path = REPOSITORY_ROOT / "n8n/workflows/sheets-writer.json"
    writer_text = writer_path.read_text(encoding="utf-8")
    assert "String(owners[0].telegram_user_id) !== op.actor_key" in writer_text
    assert "String(owners[0].telegram_chat_id) !== intent.chat_key" in writer_text


def _decompress_pdf_streams(raw_pdf: bytes) -> str:
    pattern: re.Pattern[bytes] = re.compile(
        rb"stream\r?\n(.*?)\r?\nendstream", re.DOTALL
    )
    raw_text = b"".join(
        zlib.decompress(match.group(1)) for match in pattern.finditer(raw_pdf)
    )
    return raw_text.decode("cp1252", errors="replace")


def test_telegram_public_quote_pdf_contract_rejects_and_omits_private_fields(
    tmp_path: Path,
) -> None:
    valid_doc = TelegramPublicQuoteDocument.model_validate(
        {
            "chat_id": "555001",
            "filename": "cotizacion-COT-SEC-01.pdf",
            "caption": "Cotización pública",
            "quote": {
                "quote_id": "COT-SEC-01",
                "status": "quoted",
                "created_at": "2026-12-01T15:00:00+00:00",
                "business_date": "2026-12-01",
                "valid_until": "2026-12-03T23:59:59+00:00",
                "currency_code": "COP",
                "sale_total": "1480000",
                "tax_treatment": "Valor antes de impuestos",
                "public_terms": "Vigencia 48 horas; no reserva inventario.",
                "estimated_delivery": "2026-12-05",
                "source": "synthetic_demo",
            },
            "lines": [
                {
                    "product_id": "AW-749",
                    "product_name": "Road-150 Red, 62",
                    "quantity": 1,
                    "sale_unit_price": "1480000",
                    "sale_currency": "COP",
                    "subtotal": "1480000",
                    "lead_days": 4,
                    "source": "synthetic_demo",
                }
            ],
        }
    )

    quote_payload = valid_doc.quote.to_report_payload()
    line_payload = valid_doc.lines[0].to_report_payload()
    assert set(quote_payload).isdisjoint(INTERNAL_QUOTE_FIELDS)
    assert set(line_payload).isdisjoint(INTERNAL_LINE_FIELDS)

    for private_key in (*INTERNAL_QUOTE_FIELDS, "customer_id", "private_note"):
        with pytest.raises(ValidationError):
            _ = TelegramPublicQuoteDocument.model_validate(
                {
                    "chat_id": "555001",
                    "filename": "cotizacion-COT-SEC-01.pdf",
                    "quote": {**quote_payload, private_key: "SECRET-VAL"},
                    "lines": [line_payload],
                }
            )

    for private_line_key in INTERNAL_LINE_FIELDS:
        with pytest.raises(ValidationError):
            _ = TelegramPublicQuoteDocument.model_validate(
                {
                    "chat_id": "555001",
                    "filename": "cotizacion-COT-SEC-01.pdf",
                    "quote": quote_payload,
                    "lines": [{**line_payload, private_line_key: "SECRET-VAL"}],
                }
            )

    pdf_bytes = render_public_quote_pdf(valid_doc)
    assert pdf_bytes.startswith(b"%PDF-")

    stream_text = _decompress_pdf_streams(pdf_bytes)
    pdf_file = tmp_path / valid_doc.filename
    _ = pdf_file.write_bytes(pdf_bytes)

    forbidden_terms = (
        "USO INTERNO ADMINISTRATIVO",
        "CONFIDENCIAL",
        "Costo total interno",
        "Utilidad estimada",
        "Margen estimado",
        "Presupuesto",
        "Valor TRM",
        "Código de proveedor",
        "Código de oferta",
        "Costo unitario",
        "Registro de origen",
        "supplier_id",
        "internal_cost_total",
        "estimated_profit",
        "estimated_margin",
    )
    report = inspect_pdf(
        pdf_file,
        tmp_path / "renders",
        max_pages=2,
        required_texts=("COT-SEC-01", "1480000", "AW-749", "no reserva inventario"),
        forbidden_texts=forbidden_terms,
    )
    assert report.passed is True
    for term in forbidden_terms:
        assert term.lower() not in stream_text.lower()
