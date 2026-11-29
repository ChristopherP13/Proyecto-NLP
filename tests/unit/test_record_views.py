from __future__ import annotations

from typing import TYPE_CHECKING

from app.components.record_views import (
    build_summary_table,
    extract_detail_sections,
    parse_embedded_json,
    record_title_and_subtitle,
)

if TYPE_CHECKING:
    from app.services.admin_contracts import JsonObject


def test_parse_embedded_json_translates_product_specs_and_policy_weights() -> None:
    specs = parse_embedded_json(
        '{"color":"Red","size":"44","weight":13.77,"product_line":"R "}'
    )
    assert specs == {
        "Color": "Rojo",
        "Talla": "44",
        "Peso": "13.77 lb",
        "Línea": "Ruta",
    }

    weights = parse_embedded_json('{"price":0.5,"lead_days":0.3,"warranty":0.2}')
    assert weights == {
        "Peso precio": "50%",
        "Peso tiempo de entrega": "30%",
        "Peso garantía": "20%",
    }
    assert parse_embedded_json("plain text") is None


def test_record_views_mask_sensitive_fields_for_non_admin_roles() -> None:
    offer_row: JsonObject = {
        "row_number": 2,
        "offer_id": "OFF-DEMO-001",
        "supplier_id": "SUP-DEMO-01",
        "product_id": "AW-749",
        "unit_cost": 1850000,
        "source_currency": "COP",
        "offer_status": "active",
        "availability": 15,
        "lead_days": 3,
        "source": "synthetic_demo",
    }
    admin_rows = build_summary_table("offers", [offer_row], "admin")
    op_rows = build_summary_table("offers", [offer_row], "operator")
    assert admin_rows[0]["Costo unitario"] == "COP $1,850,000"
    assert "Costo unitario" not in op_rows[0]

    main_op, _, tech_op = extract_detail_sections(offer_row, "operator")
    labels_op = {label for label, _ in main_op}
    assert "Costo unitario" not in labels_op
    assert "ID de proveedor" not in labels_op
    assert not any("Costo unitario" in k or "ID de proveedor" in k for k, _ in tech_op)

    title, sub = record_title_and_subtitle(
        "products",
        {
            "product_id": "AW-749",
            "sku": "BK-R93R-62",
            "nombre_espanol": "Road-150 Red, 62",
        },
    )
    assert title == "Road-150 Red, 62"
    assert sub == "AW-749 · BK-R93R-62"


def test_missing_currency_on_historical_price_does_not_assume_cop() -> None:
    product_row: JsonObject = {
        "product_id": "AW-749",
        "reference_cost": "2171.2942",
        "reference_price": "3578.27",
        "currency_code": "",
        "status": "historical",
        "source": "adventureworks_derived",
    }
    main_fields, _, _ = extract_detail_sections(product_row, "admin")
    fields = dict(main_fields)
    assert fields["Precio de referencia histórico"] == "3,578.27 (sin moneda)"
    assert fields["Costo de referencia histórico"] == "2,171.2942 (sin moneda)"
