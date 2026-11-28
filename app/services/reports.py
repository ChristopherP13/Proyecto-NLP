"""Generate separate public quotation and administrative evidence documents."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

from fpdf import FPDF
from fpdf.enums import XPos

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from app.services.n8n_client import JsonValue

PUBLIC_QUOTE_FIELDS: Final = (
    "quote_id",
    "status",
    "created_at",
    "business_date",
    "valid_until",
    "currency_code",
    "sale_total",
    "tax_treatment",
    "public_terms",
    "estimated_delivery",
)
PUBLIC_LINE_FIELDS: Final = (
    "product_id",
    "product_name",
    "quantity",
    "sale_unit_price",
    "sale_currency",
    "subtotal",
    "lead_days",
    "source",
)
INTERNAL_QUOTE_FIELDS: Final = (
    "budget",
    "internal_cost_total",
    "estimated_profit",
    "estimated_margin",
    "trm_pair",
    "trm_value",
    "trm_valid_from",
    "trm_valid_to",
    "trm_retrieved_at",
    "trm_source",
)
INTERNAL_LINE_FIELDS: Final = (
    "supplier_id",
    "offer_id",
    "source_unit_cost",
    "source_currency",
    "internal_unit_cost_cop",
    "source_record_id",
)
FIELD_LABELS: Final = {
    "quote_id": "Cotización",
    "status": "Estado",
    "created_at": "Fecha de creación",
    "business_date": "Fecha comercial",
    "valid_until": "Válida hasta",
    "currency_code": "Moneda",
    "sale_total": "Total de venta",
    "tax_treatment": "Tratamiento de impuestos",
    "public_terms": "Condiciones comerciales",
    "estimated_delivery": "Entrega estimada",
    "product_id": "Código de producto",
    "product_name": "Producto",
    "quantity": "Cantidad",
    "sale_unit_price": "Precio unitario",
    "sale_currency": "Moneda de venta",
    "subtotal": "Subtotal",
    "lead_days": "Plazo en días",
    "source": "Fuente",
    "budget": "Presupuesto",
    "internal_cost_total": "Costo total interno",
    "estimated_profit": "Utilidad estimada",
    "estimated_margin": "Margen estimado",
    "trm_pair": "Par TRM",
    "trm_value": "Valor TRM",
    "trm_valid_from": "TRM válida desde",
    "trm_valid_to": "TRM válida hasta",
    "trm_retrieved_at": "TRM consultada el",
    "trm_source": "Fuente TRM",
    "supplier_id": "Código de proveedor",
    "offer_id": "Código de oferta",
    "source_unit_cost": "Costo unitario de origen",
    "source_currency": "Moneda de origen",
    "internal_unit_cost_cop": "Costo unitario interno COP",
    "source_record_id": "Registro de origen",
}


def _render(
    title: str,
    quote: Mapping[str, JsonValue],
    lines: Sequence[Mapping[str, JsonValue]],
    *,
    internal: bool,
) -> bytes:
    pdf = FPDF(format="A4")
    pdf.core_fonts_encoding = "cp1252"
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.add_page()
    pdf.set_font("helvetica", size=15)
    _ = pdf.multi_cell(0, 8, text=title, new_x=XPos.LMARGIN)
    pdf.set_font("helvetica", size=10)
    fields = PUBLIC_QUOTE_FIELDS + (INTERNAL_QUOTE_FIELDS if internal else ())
    line_fields = PUBLIC_LINE_FIELDS + (INTERNAL_LINE_FIELDS if internal else ())
    for field in fields:
        value = quote.get(field)
        if isinstance(value, str | int | float | bool):
            _ = pdf.multi_cell(
                0, 6, text=f"{FIELD_LABELS[field]}: {value}", new_x=XPos.LMARGIN
            )
    for line in lines:
        pdf.ln(4)
        for field in line_fields:
            value = line.get(field)
            if isinstance(value, str | int | float | bool):
                _ = pdf.multi_cell(
                    0, 6, text=f"{FIELD_LABELS[field]}: {value}", new_x=XPos.LMARGIN
                )
    if not internal:
        pdf.ln(4)
        _ = pdf.multi_cell(0, 6, text="La cotización no reserva inventario.")
    return bytes(pdf.output())


def customer_quote_pdf(
    quote: Mapping[str, JsonValue], lines: Sequence[Mapping[str, JsonValue]]
) -> bytes:
    """Render only explicitly public quote and line fields."""
    return _render("Cotización comercial", quote, lines, internal=False)


def profitability_pdf(
    quote: Mapping[str, JsonValue], lines: Sequence[Mapping[str, JsonValue]]
) -> bytes:
    """Render the administrative financial evidence separately."""
    return _render(
        "Informe interno de rentabilidad estimada", quote, lines, internal=True
    )
