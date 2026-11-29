from __future__ import annotations

from datetime import date
from decimal import Decimal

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


def _setup() -> tuple[list[ProductRecord], list[SupplierRecord]]:
    products = [
        ProductRecord(
            product_id="AW-749",
            sku="BK-R93R-62",
            name="Road-150 Red, 62",
            category="Bicicletas",
            subcategory="Road Bikes",
            source="adventureworks_derived",
        )
    ]
    suppliers = [
        SupplierRecord(supplier_id="SUP-A", name="Alpha", status="active"),
        SupplierRecord(supplier_id="SUP-B", name="Beta", status="active"),
    ]
    return products, suppliers


def test_ranking_weights_must_be_non_negative_and_sum_to_one() -> None:
    with pytest.raises(ValueError, match="sumar exactamente 1"):
        _ = RankingWeights(
            price=Decimal("0.6"),
            lead_days=Decimal("0.3"),
            warranty=Decimal("0.2"),
        )
    with pytest.raises(ValueError, match="no negativos"):
        _ = RankingWeights(
            price=Decimal("1.2"),
            lead_days=Decimal("-0.2"),
            warranty=Decimal(0),
        )


def test_missing_warranty_scores_zero_when_peer_provides_verified_warranty() -> None:
    products, suppliers = _setup()
    policy = CommercialPolicy(
        min_margin=Decimal("0.20"),
        logistics_cost_cop=Decimal(0),
        weights=RankingWeights(
            price=Decimal("0.4"),
            lead_days=Decimal("0.2"),
            warranty=Decimal("0.4"),
        ),
    )
    offers = [
        SupplierOffer(
            offer_id="OFF-NO-WARR",
            supplier_id="SUP-A",
            product_id="AW-749",
            unit_cost=Decimal(100000),
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            lead_days=2,
            warranty_months=None,
            availability=10,
            reference_date=date(2026, 11, 26),
            valid_from=date(2026, 1, 1),
            valid_to=date(2027, 12, 31),
            source="synthetic_demo",
        ),
        SupplierOffer(
            offer_id="OFF-WITH-WARR",
            supplier_id="SUP-B",
            product_id="AW-749",
            unit_cost=Decimal(100000),
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            lead_days=2,
            warranty_months=12,
            availability=10,
            reference_date=date(2026, 11, 26),
            valid_from=date(2026, 1, 1),
            valid_to=date(2027, 12, 31),
            source="synthetic_demo",
        ),
    ]
    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=policy,
    )

    assert [c.offer_id for c in result.ranked] == ["OFF-WITH-WARR", "OFF-NO-WARR"]
    assert result.ranked[0].score == Decimal("1.000000")
    assert result.ranked[1].score == Decimal("0.600000")


def test_redistributes_missing_criterion_weight_when_all_candidates_lack_it() -> None:
    products, suppliers = _setup()
    policy = CommercialPolicy(
        min_margin=Decimal("0.20"),
        logistics_cost_cop=Decimal(0),
        weights=RankingWeights(
            price=Decimal("0.6"),
            lead_days=Decimal("0.2"),
            warranty=Decimal("0.2"),
        ),
    )
    offers = [
        SupplierOffer(
            offer_id="OFF-A",
            supplier_id="SUP-A",
            product_id="AW-749",
            unit_cost=Decimal(100000),
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            lead_days=2,
            warranty_months=None,
            availability=10,
            reference_date=date(2026, 11, 26),
            valid_from=date(2026, 1, 1),
            valid_to=date(2027, 12, 31),
            source="synthetic_demo",
        ),
        SupplierOffer(
            offer_id="OFF-B",
            supplier_id="SUP-B",
            product_id="AW-749",
            unit_cost=Decimal(100000),
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            lead_days=5,
            warranty_months=None,
            availability=10,
            reference_date=date(2026, 11, 26),
            valid_from=date(2026, 1, 1),
            valid_to=date(2027, 12, 31),
            source="synthetic_demo",
        ),
    ]
    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=policy,
    )

    # Redistributed weights: price=0.75, lead_days=0.25 -> fast scores 1.0, slow 0.75
    assert result.ranked[0].offer_id == "OFF-A"
    assert result.ranked[0].score == Decimal("1.000000")
    assert result.ranked[1].score == Decimal("0.750000")


def test_tie_breaking_is_deterministic() -> None:
    products, suppliers = _setup()
    policy = CommercialPolicy(
        min_margin=Decimal("0.20"),
        logistics_cost_cop=Decimal(0),
        weights=RankingWeights(
            price=Decimal("0.5"),
            lead_days=Decimal("0.3"),
            warranty=Decimal("0.2"),
        ),
    )
    offers = [
        SupplierOffer(
            offer_id="OFF-2",
            supplier_id="SUP-B",
            product_id="AW-749",
            unit_cost=Decimal(100000),
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            lead_days=3,
            warranty_months=12,
            availability=10,
            reference_date=date(2026, 11, 26),
            valid_from=date(2026, 1, 1),
            valid_to=date(2027, 12, 31),
            source="synthetic_demo",
        ),
        SupplierOffer(
            offer_id="OFF-1",
            supplier_id="SUP-A",
            product_id="AW-749",
            unit_cost=Decimal(100000),
            source_currency="COP",
            offer_status="active",
            min_qty=1,
            lead_days=3,
            warranty_months=12,
            availability=10,
            reference_date=date(2026, 11, 26),
            valid_from=date(2026, 1, 1),
            valid_to=date(2027, 12, 31),
            source="synthetic_demo",
        ),
    ]
    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=policy,
    )

    assert [c.offer_id for c in result.ranked] == ["OFF-1", "OFF-2"]
