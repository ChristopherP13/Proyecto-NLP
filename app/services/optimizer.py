"""Deterministic commercial optimizer, constraint filter, and supplier ranker."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date  # noqa: TC003
from decimal import ROUND_HALF_UP, Decimal
from typing import TYPE_CHECKING, ClassVar, Final, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

if TYPE_CHECKING:
    from collections.abc import Sequence

ZERO: Final = Decimal(0)
ONE: Final = Decimal(1)
COP_UNIT: Final = Decimal(1)
CENT_UNIT: Final = Decimal("0.01")
MARGIN_PRECISION: Final = Decimal("0.0001")
SCORE_PRECISION: Final = Decimal("0.000001")
DATA_INSUFFICIENCY_REASONS: Final = frozenset(
    {"missing_source", "unknown_currency", "missing_or_invalid_trm"}
)

type RejectionReason = Literal[
    "missing_source",
    "inactive_supplier",
    "inactive_offer",
    "expired_offer",
    "unknown_currency",
    "missing_or_invalid_trm",
    "below_moq",
    "above_max_qty",
    "insufficient_availability",
    "exceeds_lead_days",
    "spec_mismatch",
    "invalid_sale_price",
    "margin_below_minimum",
    "exceeds_budget",
]


def _round_cop(amount: Decimal) -> Decimal:
    return amount.quantize(COP_UNIT, rounding=ROUND_HALF_UP)


def _minimum_viable_price(
    raw_cost_total: Decimal,
    rounded_cost_total: Decimal,
    min_margin: Decimal,
) -> Decimal:
    effective_cost = max(raw_cost_total, rounded_cost_total)
    if effective_cost <= ZERO:
        return ZERO
    candidate = _round_cop(effective_cost / (ONE - min_margin))
    while candidate <= ZERO or (candidate - effective_cost) / candidate < min_margin:
        candidate += COP_UNIT
    return candidate


class TrmSnapshot(BaseModel):
    """Verified USD/COP exchange rate bound to a validity interval."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    pair: Literal["USD/COP"] = "USD/COP"
    value: Decimal
    valid_from: date
    valid_to: date
    retrieved_at: str = Field(min_length=1)
    source: str = Field(min_length=1)

    def is_valid_for(self, business_date: date) -> bool:
        """Check whether the TRM is positive and covers the commercial date."""
        return self.value > ZERO and self.valid_from <= business_date <= self.valid_to


class RankingWeights(BaseModel):
    """Normalized multi-criteria scoring weights summing exactly to one."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    price: Decimal
    lead_days: Decimal
    warranty: Decimal

    @model_validator(mode="after")
    def validate_sum(self) -> Self:
        """Reject negative weights or weight totals different from one."""
        if (
            self.price < ZERO
            or self.lead_days < ZERO
            or self.warranty < ZERO
            or self.price + self.lead_days + self.warranty != ONE
        ):
            msg = "Los pesos del ranking deben ser no negativos y sumar exactamente 1."
            raise ValueError(msg)
        return self


class CommercialPolicy(BaseModel):
    """Commercial profitability and stock validation rules."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    min_margin: Decimal
    discount_limit: Decimal | None = None
    logistics_cost_cop: Decimal = ZERO
    currency_code: Literal["COP"] = "COP"
    tax_treatment: str = "before_tax"
    weights: RankingWeights
    require_sufficient_stock: bool = True
    source: str = "synthetic_demo"

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        """Ensure margin floor stays strictly in [0, 1) and costs are non-negative."""
        if not (ZERO <= self.min_margin < ONE):
            msg = "El margen mínimo debe estar en [0, 1)."
            raise ValueError(msg)
        if self.logistics_cost_cop < ZERO:
            msg = "El costo logístico no puede ser negativo."
            raise ValueError(msg)
        if self.discount_limit is not None and not (ZERO <= self.discount_limit < ONE):
            msg = "El límite de descuento debe estar en [0, 1)."
            raise ValueError(msg)
        return self


class ProductRecord(BaseModel):
    """Catalog product entry with normalized attributes."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    product_id: str = Field(min_length=1)
    sku: str = Field(min_length=1)
    name: str = Field(min_length=1)
    category: str = Field(min_length=1)
    subcategory: str | None = None
    specs: dict[str, str] = Field(default_factory=dict)
    status: str = "historical"
    source: str = Field(min_length=1)


class SupplierRecord(BaseModel):
    """Supplier master entry used only in administrative evaluation."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    supplier_id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    status: str = Field(min_length=1)


class SupplierOffer(BaseModel):
    """Sourced supplier offer candidate in COP or USD."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    offer_id: str = Field(min_length=1)
    supplier_id: str = Field(min_length=1)
    product_id: str = Field(min_length=1)
    unit_cost: Decimal
    source_currency: str | None = None
    offer_status: str = Field(min_length=1)
    min_qty: int = Field(strict=True, ge=1)
    max_qty: int | None = None
    lead_days: int | None = None
    warranty_months: int | None = None
    availability: int | None = None
    availability_source: str | None = None
    reference_date: date
    valid_from: date
    valid_to: date
    source: str = ""
    source_record_id: str | None = None


class OptimizationRequest(BaseModel):
    """Customer or administrative quotation constraints."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    product_id: str = Field(min_length=1)
    quantity: int = Field(strict=True, ge=1)
    business_date: date
    budget_cop: Decimal | None = None
    max_lead_days: int | None = None
    required_specs: dict[str, str] = Field(default_factory=dict)
    proposed_sale_total_cop: Decimal | None = None
    allow_alternatives: bool = False


class RejectedCandidate(BaseModel):
    """Traceable reason an offer failed hard commercial constraints."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    offer_id: str
    product_id: str
    supplier_id: str
    reason: RejectionReason
    detail: str


class EvaluatedCandidate(BaseModel):
    """Viable administrative offer candidate with exact COP math and score."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    offer_id: str
    supplier_id: str
    product_id: str
    product_name: str
    quantity: int
    unit_cost: Decimal
    source_currency: Literal["COP", "USD"]
    trm_value: Decimal | None
    internal_cost_total_cop: Decimal
    min_sale_price_cop: Decimal
    sale_total_cop: Decimal
    sale_unit_price_cop: Decimal
    estimated_profit_cop: Decimal
    estimated_margin: Decimal
    lead_days: int | None
    warranty_months: int | None
    availability: int | None
    is_alternative: bool
    source: str
    score: Decimal


class PublicQuoteProjection(BaseModel):
    """Strict customer-facing projection without supplier or cost fields."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    product_id: str
    product_name: str
    quantity: int
    sale_unit_price: Decimal
    total: Decimal
    currency_code: Literal["COP"] = "COP"
    availability_public: str
    estimated_lead_days: int | None
    warranty_months: int | None
    is_alternative: bool
    tax_treatment: str
    source_label: str


class OptimizationResult(BaseModel):
    """Deterministic optimization output separating internal and public views."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    status: Literal[
        "viable", "viable_with_alternative", "not_viable", "insufficient_data"
    ]
    recommended: EvaluatedCandidate | None
    ranked: tuple[EvaluatedCandidate, ...]
    rejected: tuple[RejectedCandidate, ...]
    public_projection: PublicQuoteProjection | None
    justification: str


@dataclass(frozen=True, slots=True)
class _EvalContext:
    product_map: dict[str, ProductRecord]
    supplier_map: dict[str, SupplierRecord]
    request: OptimizationRequest
    policy: CommercialPolicy
    trm: TrmSnapshot | None


def _rejection(
    offer: SupplierOffer, reason: RejectionReason, detail: str
) -> RejectedCandidate:
    return RejectedCandidate(
        offer_id=offer.offer_id,
        product_id=offer.product_id,
        supplier_id=offer.supplier_id,
        reason=reason,
        detail=detail,
    )


def _check_specs(product: ProductRecord, required_specs: dict[str, str]) -> bool:
    for key, expected in required_specs.items():
        actual = product.specs.get(key)
        if actual is None or actual.strip().lower() != expected.strip().lower():
            return False
    return True


def _check_status_and_dates(
    offer: SupplierOffer,
    supplier: SupplierRecord | None,
    business_date: date,
) -> RejectedCandidate | None:
    checks: tuple[tuple[bool, RejectionReason, str], ...] = (
        (not offer.source.strip(), "missing_source", "Oferta sin fuente verificable."),
        (
            supplier is None or supplier.status != "active",
            "inactive_supplier",
            "Proveedor ausente o inactivo.",
        ),
        (offer.offer_status != "active", "inactive_offer", "La oferta no está activa."),
        (
            not (offer.valid_from <= business_date <= offer.valid_to),
            "expired_offer",
            f"Oferta fuera de vigencia ({offer.valid_from} a {offer.valid_to}).",
        ),
    )
    for failed, reason, detail in checks:
        if failed:
            return _rejection(offer, reason, detail)
    return None


def _check_operational_limits(
    offer: SupplierOffer,
    product: ProductRecord,
    request: OptimizationRequest,
    policy: CommercialPolicy,
) -> RejectedCandidate | None:
    checks: tuple[tuple[bool, RejectionReason, str], ...] = (
        (
            request.quantity < offer.min_qty,
            "below_moq",
            f"Cantidad {request.quantity} inferior al MOQ ({offer.min_qty}).",
        ),
        (
            offer.max_qty is not None and request.quantity > offer.max_qty,
            "above_max_qty",
            f"Cantidad {request.quantity} supera máximo permitido ({offer.max_qty}).",
        ),
        (
            policy.require_sufficient_stock
            and (offer.availability is None or offer.availability < request.quantity),
            "insufficient_availability",
            "Disponibilidad del proveedor insuficiente o no verificada.",
        ),
        (
            request.max_lead_days is not None
            and (offer.lead_days is None or offer.lead_days > request.max_lead_days),
            "exceeds_lead_days",
            "Tiempo de entrega supera el límite solicitado.",
        ),
        (
            bool(request.required_specs)
            and not _check_specs(product, request.required_specs),
            "spec_mismatch",
            "El producto no cumple las especificaciones solicitadas.",
        ),
    )
    for failed, reason, detail in checks:
        if failed:
            return _rejection(offer, reason, detail)
    return None


def _resolve_cop_cost(
    offer: SupplierOffer,
    business_date: date,
    trm: TrmSnapshot | None,
) -> tuple[Literal["COP", "USD"], Decimal | None, Decimal] | RejectedCandidate:
    if offer.source_currency == "COP":
        return ("COP", None, offer.unit_cost)
    if offer.source_currency == "USD":
        if trm is None or not trm.is_valid_for(business_date):
            return _rejection(
                offer,
                "missing_or_invalid_trm",
                "Falta TRM oficial vigente para convertir oferta en USD.",
            )
        return ("USD", trm.value, offer.unit_cost * trm.value)
    return _rejection(
        offer,
        "unknown_currency",
        f"Moneda no soportada o ausente: {offer.source_currency!r}.",
    )


def _evaluate_single_offer(
    offer: SupplierOffer,
    product: ProductRecord,
    ctx: _EvalContext,
    *,
    is_alternative: bool,
) -> EvaluatedCandidate | RejectedCandidate:
    precheck = _check_status_and_dates(
        offer, ctx.supplier_map.get(offer.supplier_id), ctx.request.business_date
    ) or _check_operational_limits(offer, product, ctx.request, ctx.policy)
    if precheck is not None:
        return precheck

    resolved = _resolve_cop_cost(offer, ctx.request.business_date, ctx.trm)
    if isinstance(resolved, RejectedCandidate):
        return resolved
    currency, trm_value, unit_cost_cop = resolved

    qty = Decimal(ctx.request.quantity)
    raw_cost_total = unit_cost_cop * qty + ctx.policy.logistics_cost_cop
    internal_cost_total_cop = _round_cop(raw_cost_total)
    min_sale_price_cop = _minimum_viable_price(
        raw_cost_total, internal_cost_total_cop, ctx.policy.min_margin
    )

    proposed = ctx.request.proposed_sale_total_cop
    sale_total_cop = (
        _round_cop(proposed) if proposed is not None else min_sale_price_cop
    )
    if (proposed is not None and proposed <= ZERO) or sale_total_cop <= ZERO:
        return _rejection(
            offer, "invalid_sale_price", "El precio de venta debe ser positivo."
        )

    estimated_profit_cop = sale_total_cop - internal_cost_total_cop
    raw_margin = estimated_profit_cop / sale_total_cop
    if raw_margin < ctx.policy.min_margin or sale_total_cop < min_sale_price_cop:
        return _rejection(
            offer,
            "margin_below_minimum",
            "Margen estimado por debajo del mínimo de política.",
        )
    if ctx.request.budget_cop is not None and (
        ctx.request.budget_cop <= ZERO or sale_total_cop > ctx.request.budget_cop
    ):
        return _rejection(
            offer,
            "exceeds_budget",
            f"Total {sale_total_cop} COP supera presupuesto {ctx.request.budget_cop}.",
        )

    return EvaluatedCandidate(
        offer_id=offer.offer_id,
        supplier_id=offer.supplier_id,
        product_id=product.product_id,
        product_name=product.name,
        quantity=ctx.request.quantity,
        unit_cost=offer.unit_cost,
        source_currency=currency,
        trm_value=trm_value,
        internal_cost_total_cop=internal_cost_total_cop,
        min_sale_price_cop=min_sale_price_cop,
        sale_total_cop=sale_total_cop,
        sale_unit_price_cop=(sale_total_cop / qty).quantize(
            CENT_UNIT, rounding=ROUND_HALF_UP
        ),
        estimated_profit_cop=estimated_profit_cop,
        estimated_margin=raw_margin.quantize(MARGIN_PRECISION, rounding=ROUND_HALF_UP),
        lead_days=offer.lead_days,
        warranty_months=offer.warranty_months,
        availability=offer.availability,
        is_alternative=is_alternative,
        source=offer.source,
        score=ZERO,
    )


def _normalize_lower_is_better(
    values: Sequence[Decimal | None],
) -> list[Decimal | None]:
    present = [v for v in values if v is not None]
    if not present:
        return [None for _ in values]
    low = min(present)
    high = max(present)
    if high == low:
        return [ONE if v is not None else ZERO for v in values]
    span = high - low
    return [(high - v) / span if v is not None else ZERO for v in values]


def _normalize_higher_is_better(
    values: Sequence[Decimal | None],
) -> list[Decimal | None]:
    present = [v for v in values if v is not None]
    if not present:
        return [None for _ in values]
    low = min(present)
    high = max(present)
    if high == low:
        return [ONE if v is not None else ZERO for v in values]
    span = high - low
    return [(v - low) / span if v is not None else ZERO for v in values]


def _effective_weights(
    weights: RankingWeights,
    *,
    has_price: bool,
    has_lead_days: bool,
    has_warranty: bool,
) -> tuple[Decimal, Decimal, Decimal]:
    raw = (
        weights.price if has_price else ZERO,
        weights.lead_days if has_lead_days else ZERO,
        weights.warranty if has_warranty else ZERO,
    )
    active_sum = sum(raw, ZERO)
    if active_sum <= ZERO:
        return (ONE, ZERO, ZERO)
    return (raw[0] / active_sum, raw[1] / active_sum, raw[2] / active_sum)


def _score_and_rank(
    candidates: Sequence[EvaluatedCandidate], weights: RankingWeights
) -> tuple[EvaluatedCandidate, ...]:
    if not candidates:
        return ()
    price_scores = _normalize_lower_is_better([c.sale_total_cop for c in candidates])
    lead_scores = _normalize_lower_is_better(
        [Decimal(c.lead_days) if c.lead_days is not None else None for c in candidates]
    )
    warranty_scores = _normalize_higher_is_better(
        [
            Decimal(c.warranty_months) if c.warranty_months is not None else None
            for c in candidates
        ]
    )
    w_price, w_lead, w_warranty = _effective_weights(
        weights,
        has_price=any(s is not None for s in price_scores),
        has_lead_days=any(s is not None for s in lead_scores),
        has_warranty=any(s is not None for s in warranty_scores),
    )
    scored: list[EvaluatedCandidate] = []
    for idx, candidate in enumerate(candidates):
        total_score = (
            w_price * (price_scores[idx] or ZERO)
            + w_lead * (lead_scores[idx] or ZERO)
            + w_warranty * (warranty_scores[idx] or ZERO)
        ).quantize(SCORE_PRECISION, rounding=ROUND_HALF_UP)
        scored.append(candidate.model_copy(update={"score": total_score}))

    scored.sort(
        key=lambda c: (
            -c.score,
            c.sale_total_cop,
            c.lead_days if c.lead_days is not None else 10**9,
            -(c.warranty_months if c.warranty_months is not None else -1),
            c.offer_id,
            c.supplier_id,
        )
    )
    return tuple(scored)


def build_public_projection(
    candidate: EvaluatedCandidate, policy: CommercialPolicy
) -> PublicQuoteProjection:
    """Project only customer-safe quotation fields with an explicit allowlist."""
    availability_public = (
        f"Disponible ({candidate.availability} unidades)"
        if candidate.availability is not None
        else "Disponibilidad por confirmar"
    )
    source_label = (
        "Oferta de demostración sintética"
        if candidate.source == "synthetic_demo"
        else candidate.source
    )
    return PublicQuoteProjection(
        product_id=candidate.product_id,
        product_name=candidate.product_name,
        quantity=candidate.quantity,
        sale_unit_price=candidate.sale_unit_price_cop,
        total=candidate.sale_total_cop,
        currency_code=policy.currency_code,
        availability_public=availability_public,
        estimated_lead_days=candidate.lead_days,
        warranty_months=candidate.warranty_months,
        is_alternative=candidate.is_alternative,
        tax_treatment=policy.tax_treatment,
        source_label=source_label,
    )


def _evaluate_group(
    group_offers: Sequence[SupplierOffer],
    ctx: _EvalContext,
    *,
    is_alternative: bool,
) -> tuple[list[EvaluatedCandidate], list[RejectedCandidate]]:
    viable: list[EvaluatedCandidate] = []
    rejected: list[RejectedCandidate] = []
    for offer in group_offers:
        product = ctx.product_map.get(offer.product_id)
        if product is None:
            rejected.append(
                _rejection(offer, "missing_source", "Producto no encontrado.")
            )
            continue
        outcome = _evaluate_single_offer(
            offer, product, ctx, is_alternative=is_alternative
        )
        if isinstance(outcome, EvaluatedCandidate):
            viable.append(outcome)
        else:
            rejected.append(outcome)
    return viable, rejected


def evaluate_offers(  # noqa: PLR0913
    request: OptimizationRequest,
    *,
    products: Sequence[ProductRecord],
    suppliers: Sequence[SupplierRecord],
    offers: Sequence[SupplierOffer],
    policy: CommercialPolicy,
    trm: TrmSnapshot | None = None,
) -> OptimizationResult:
    """Filter hard constraints before deterministic scoring and select best offer."""
    ctx = _EvalContext(
        product_map={p.product_id: p for p in products},
        supplier_map={s.supplier_id: s for s in suppliers},
        request=request,
        policy=policy,
        trm=trm,
    )
    target = ctx.product_map.get(request.product_id)
    if target is None:
        return OptimizationResult(
            status="insufficient_data",
            recommended=None,
            ranked=(),
            rejected=(),
            public_projection=None,
            justification="El producto solicitado no existe en el catálogo verificado.",
        )

    direct_offers = [o for o in offers if o.product_id == target.product_id]
    viable, rejected = _evaluate_group(direct_offers, ctx, is_alternative=False)
    if viable:
        ranked = _score_and_rank(viable, policy.weights)
        best = ranked[0]
        return OptimizationResult(
            status="viable",
            recommended=best,
            ranked=ranked,
            rejected=tuple(rejected),
            public_projection=build_public_projection(best, policy),
            justification=(
                f"Oferta óptima {best.offer_id} para {best.product_id} con puntaje "
                f"{best.score} y margen {best.estimated_margin}."
            ),
        )

    if request.allow_alternatives:
        alt_offers = [
            o
            for o in offers
            if o.product_id != target.product_id
            and (alt_prod := ctx.product_map.get(o.product_id)) is not None
            and alt_prod.category == target.category
            and (
                target.subcategory is None or alt_prod.subcategory == target.subcategory
            )
        ]
        alt_viable, alt_rejected = _evaluate_group(alt_offers, ctx, is_alternative=True)
        rejected.extend(alt_rejected)
        if alt_viable:
            ranked = _score_and_rank(alt_viable, policy.weights)
            best = ranked[0]
            return OptimizationResult(
                status="viable_with_alternative",
                recommended=best,
                ranked=ranked,
                rejected=tuple(rejected),
                public_projection=build_public_projection(best, policy),
                justification=(
                    f"Sin oferta directa viable para {target.product_id}; "
                    f"alternativa verificada {best.product_id} ({best.offer_id}) "
                    f"con puntaje {best.score}."
                ),
            )

    direct_only_insufficient = not direct_offers or all(
        r.reason in DATA_INSUFFICIENCY_REASONS for r in rejected
    )
    status: Literal["not_viable", "insufficient_data"] = (
        "insufficient_data" if direct_only_insufficient else "not_viable"
    )
    justification = (
        "No hay ofertas con fuente, moneda o TRM verificada para cotizar."
        if status == "insufficient_data"
        else "Ninguna oferta cumple todas las restricciones comerciales vigentes."
    )
    return OptimizationResult(
        status=status,
        recommended=None,
        ranked=(),
        rejected=tuple(rejected),
        public_projection=None,
        justification=justification,
    )
