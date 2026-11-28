from __future__ import annotations

import pytest
from app.services.admin_write import OfferPayload, OrderStatusPayload, SupplierPayload
from pydantic import ValidationError


def test_supplier_rejects_whitespace_only_name() -> None:
    with pytest.raises(ValidationError):
        _ = SupplierPayload(nombre="   ", status="active")


def test_order_rejects_invalid_transition() -> None:
    with pytest.raises(ValidationError):
        _ = OrderStatusPayload(previous_status="confirmed", new_status="delivered")


def test_offer_rejects_invalid_calendar_date() -> None:
    with pytest.raises(ValidationError):
        _ = OfferPayload(
            supplier_id="SUP-1",
            product_id="BICI-1",
            unit_cost="100.00",
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            valid_from="2026-02-30",
            valid_to="2026-03-01",
        )


def test_offer_rejects_inverted_quantity_range() -> None:
    with pytest.raises(ValidationError):
        _ = OfferPayload(
            supplier_id="SUP-1",
            product_id="BICI-1",
            unit_cost="100.00",
            source_currency="COP",
            offer_status="active",
            min_qty=3,
            max_qty=2,
            valid_from="2026-02-01",
            valid_to="2026-03-01",
        )
