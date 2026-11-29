from __future__ import annotations

from decimal import Decimal

from app.components.formatting import (
    format_currency_amount,
    friendly_field_label,
    friendly_source,
    friendly_status,
)


def test_format_currency_amount_preserves_exact_decimals() -> None:
    assert format_currency_amount("COP", Decimal(1850000)) == "COP $1,850,000"
    assert format_currency_amount("USD", Decimal("440.00")) == "USD $440.00"
    assert (
        format_currency_amount("COP", Decimal("10.123456789123456789"))
        == "COP $10.123456789123456789"
    )
    assert format_currency_amount("COP", Decimal(-5000)) == "COP -$5,000"


def test_friendly_status_and_source_mappings() -> None:
    assert friendly_status("active") == "Activo"
    assert friendly_status("delivered") == "Entregado"
    assert friendly_status("custom_status") == "custom_status"

    assert friendly_source("synthetic_demo") == ("Demo sintética", "orange")
    assert friendly_source("business_sheet") == ("Hoja comercial", "green")
    assert friendly_source("adventureworks_derived") == (
        "Histórico AdventureWorks",
        "gray",
    )


def test_friendly_field_label_maps_known_and_fallback_keys() -> None:
    assert friendly_field_label("unit_cost") == "Costo unitario"
    assert friendly_field_label("min_qty") == "Cantidad mínima (MOQ)"
    assert friendly_field_label("custom_column") == "Custom column"
