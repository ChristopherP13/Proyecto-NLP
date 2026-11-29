from __future__ import annotations

from datetime import date
from decimal import Decimal

from app.services.optimizer import (
    CommercialPolicy,
    OptimizationRequest,
    ProductRecord,
    RankingWeights,
    SupplierOffer,
    SupplierRecord,
    TrmSnapshot,
    evaluate_offers,
)


def _policy(
    *,
    min_margin: str = "0.20",
    logistics: int = 35000,
    require_stock: bool = True,
) -> CommercialPolicy:
    return CommercialPolicy(
        min_margin=Decimal(min_margin),
        discount_limit=Decimal("0.10"),
        logistics_cost_cop=Decimal(logistics),
        weights=RankingWeights(
            price=Decimal("0.5"),
            lead_days=Decimal("0.3"),
            warranty=Decimal("0.2"),
        ),
        require_sufficient_stock=require_stock,
    )


def _catalog() -> tuple[list[ProductRecord], list[SupplierRecord]]:
    products = [
        ProductRecord(
            product_id="AW-749",
            sku="BK-R93R-62",
            name="Road-150 Red, 62",
            category="Bicicletas",
            subcategory="Road Bikes",
            specs={"color": "Red", "size": "62"},
            source="adventureworks_derived",
        ),
        ProductRecord(
            product_id="AW-750",
            sku="BK-R93R-44",
            name="Road-150 Red, 44",
            category="Bicicletas",
            subcategory="Road Bikes",
            specs={"color": "Red", "size": "44"},
            source="adventureworks_derived",
        ),
        ProductRecord(
            product_id="AW-771",
            sku="BK-M82S-38",
            name="Mountain-100 Silver, 38",
            category="Bicicletas",
            subcategory="Mountain Bikes",
            specs={"color": "Silver", "size": "38"},
            source="adventureworks_derived",
        ),
    ]
    suppliers = [
        SupplierRecord(supplier_id="SUP-DEMO-01", name="Andes Bike", status="active"),
        SupplierRecord(supplier_id="SUP-DEMO-02", name="Importadora", status="active"),
        SupplierRecord(supplier_id="SUP-INACT", name="Inactivo", status="inactive"),
    ]
    return products, suppliers


DEFAULT_UNIT_COST = Decimal(1850000)
DEFAULT_TRM_FROM = date(2026, 11, 26)
DEFAULT_TRM_TO = date(2026, 11, 28)


def _base_offer(
    offer_id: str = "OFF-DEMO-001",
    supplier_id: str = "SUP-DEMO-01",
    product_id: str = "AW-749",
    unit_cost: Decimal = DEFAULT_UNIT_COST,
) -> SupplierOffer:
    return SupplierOffer(
        offer_id=offer_id,
        supplier_id=supplier_id,
        product_id=product_id,
        unit_cost=unit_cost,
        source_currency="COP",
        offer_status="active",
        min_qty=1,
        max_qty=20,
        lead_days=3,
        warranty_months=12,
        availability=15,
        availability_source="synthetic_demo",
        reference_date=date(2026, 11, 26),
        valid_from=date(2026, 1, 1),
        valid_to=date(2027, 12, 31),
        source="synthetic_demo",
    )


def _trm(
    value: str = "3630.89",
    valid_from: date = DEFAULT_TRM_FROM,
    valid_to: date = DEFAULT_TRM_TO,
) -> TrmSnapshot:
    return TrmSnapshot(
        value=Decimal(value),
        valid_from=valid_from,
        valid_to=valid_to,
        retrieved_at="2026-11-28T15:00:00Z",
        source="datos.gov.co/32sa-8pi3",
    )


def test_compares_cop_and_usd_offers_with_trm_and_public_allowlist() -> None:
    products, suppliers = _catalog()
    usd_offer = SupplierOffer(
        offer_id="OFF-DEMO-002",
        supplier_id="SUP-DEMO-02",
        product_id="AW-749",
        unit_cost=Decimal("440.00"),
        source_currency="USD",
        offer_status="active",
        min_qty=1,
        max_qty=15,
        lead_days=7,
        warranty_months=24,
        availability=10,
        availability_source="synthetic_demo",
        reference_date=date(2026, 11, 26),
        valid_from=date(2026, 1, 1),
        valid_to=date(2027, 12, 31),
        source="synthetic_demo",
    )
    offers = [_base_offer(), usd_offer]
    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=2,
            business_date=date(2026, 11, 28),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=_policy(),
        trm=_trm(),
    )

    assert result.status == "viable"
    assert result.recommended is not None
    assert len(result.ranked) == 2
    assert result.recommended.offer_id == "OFF-DEMO-002"
    # 2 * 440.00 * 3630.89 + 35000 = 3230183.20 -> ROUND_HALF_UP = 3230183
    assert result.recommended.internal_cost_total_cop == Decimal(3230183)
    assert result.recommended.estimated_margin >= Decimal("0.20")

    assert result.public_projection is not None
    public_dict = result.public_projection.model_dump()
    for forbidden in (
        "supplier_id",
        "offer_id",
        "internal_cost_total_cop",
        "estimated_profit_cop",
        "estimated_margin",
        "unit_cost",
    ):
        assert forbidden not in public_dict


def test_hard_filters_reject_invalid_candidates_before_scoring() -> None:
    products, suppliers = _catalog()
    offers = [
        _base_offer("OFF-NO-SRC").model_copy(update={"source": ""}),
        _base_offer("OFF-INACT-SUP", supplier_id="SUP-INACT"),
        _base_offer("OFF-INACT").model_copy(update={"offer_status": "inactive"}),
        _base_offer("OFF-EXPIRED").model_copy(update={"valid_to": date(2026, 10, 31)}),
        _base_offer("OFF-NO-CUR").model_copy(update={"source_currency": None}),
        _base_offer("OFF-USD-NO-TRM", unit_cost=Decimal("400.00")).model_copy(
            update={"source_currency": "USD"}
        ),
        _base_offer("OFF-MOQ").model_copy(update={"min_qty": 5}),
        _base_offer("OFF-MAXQ").model_copy(update={"max_qty": 2}),
        _base_offer("OFF-NO-STOCK").model_copy(update={"availability": 2}),
        _base_offer("OFF-SLOW").model_copy(update={"lead_days": 10}),
    ]
    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=3,
            business_date=date(2026, 11, 28),
            max_lead_days=5,
            required_specs={"color": "Red"},
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=_policy(),
        trm=None,
    )

    assert result.status == "not_viable"
    assert result.recommended is None
    reasons = {r.offer_id: r.reason for r in result.rejected}
    assert reasons == {
        "OFF-NO-SRC": "missing_source",
        "OFF-INACT-SUP": "inactive_supplier",
        "OFF-INACT": "inactive_offer",
        "OFF-EXPIRED": "expired_offer",
        "OFF-NO-CUR": "unknown_currency",
        "OFF-USD-NO-TRM": "missing_or_invalid_trm",
        "OFF-MOQ": "below_moq",
        "OFF-MAXQ": "above_max_qty",
        "OFF-NO-STOCK": "insufficient_availability",
        "OFF-SLOW": "exceeds_lead_days",
    }


def test_rejects_expired_trm_and_reports_insufficient_data() -> None:
    products, suppliers = _catalog()
    offers = [
        _base_offer("OFF-USD", unit_cost=Decimal("440.00")).model_copy(
            update={"source_currency": "USD"}
        )
    ]
    expired_trm = _trm(valid_from=date(2026, 11, 1), valid_to=date(2026, 11, 20))

    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=_policy(),
        trm=expired_trm,
    )

    assert result.status == "insufficient_data"
    assert result.rejected[0].reason == "missing_or_invalid_trm"


def test_enforces_spec_mismatch_budget_and_minimum_margin() -> None:
    products, suppliers = _catalog()
    offers = [_base_offer("OFF-1", unit_cost=Decimal(1000000))]

    spec_fail = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
            required_specs={"color": "Black"},
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=_policy(),
    )
    assert spec_fail.rejected[0].reason == "spec_mismatch"

    margin_fail = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
            proposed_sale_total_cop=Decimal(1100000),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=_policy(),
    )
    assert margin_fail.rejected[0].reason == "margin_below_minimum"

    budget_fail = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
            budget_cop=Decimal(1200000),
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=_policy(),
    )
    assert budget_fail.rejected[0].reason == "exceeds_budget"


def test_viable_with_alternative_matches_same_subcategory_only() -> None:
    products, suppliers = _catalog()
    offers = [
        _base_offer("OFF-EXPENSIVE", product_id="AW-749", unit_cost=Decimal(3000000)),
        _base_offer("OFF-MTN", product_id="AW-771", unit_cost=Decimal(500000)),
        _base_offer("OFF-ROAD-ALT", product_id="AW-750", unit_cost=Decimal(120000)),
    ]
    result = evaluate_offers(
        OptimizationRequest(
            product_id="AW-749",
            quantity=1,
            business_date=date(2026, 11, 28),
            budget_cop=Decimal(500000),
            allow_alternatives=True,
        ),
        products=products,
        suppliers=suppliers,
        offers=offers,
        policy=_policy(),
    )

    assert result.status == "viable_with_alternative"
    assert result.recommended is not None
    assert result.recommended.product_id == "AW-750"
    assert result.recommended.is_alternative is True
    assert result.public_projection is not None
    assert result.public_projection.is_alternative is True
