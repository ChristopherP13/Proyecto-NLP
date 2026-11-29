"""Security tests for public allowlists, RBAC projection, and tool scoping."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Final

from app.services.optimizer import (
    CommercialPolicy,
    OptimizationRequest,
    ProductRecord,
    RankingWeights,
    SupplierOffer,
    SupplierRecord,
    evaluate_offers,
)
from app.services.users import allowed_resources, filter_row_for_role
from pydantic import TypeAdapter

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
