"""Generate separate public quotation and administrative evidence documents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final, final, override

from fpdf import FPDF
from fpdf.enums import XPos, YPos

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from app.services.n8n_client import JsonValue

type StructuredNote = str | Mapping[str, JsonValue]


@dataclass(frozen=True, slots=True)
class InternalReportExtras:
    """Optional internal justification, constraints, alternatives, and assumptions."""

    justification: str | None = None
    constraints: Sequence[StructuredNote] = ()
    alternatives: Sequence[StructuredNote] = ()
    assumptions: Sequence[str] = ()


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
FIELD_LABELS: Final[dict[str, str]] = {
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

DEFAULT_INTERNAL_ASSUMPTIONS: Final[tuple[str, ...]] = (
    (
        "Utilidad y margen corresponden a estimaciones comerciales antes de "
        "impuestos, no a utilidad neta contable."
    ),
    (
        "Prototipo académico sobre catálogo histórico AdventureWorks y/u ofertas "
        "de demostración sin validación comercial real."
    ),
)

_FONT: Final = "helvetica"
_PAGE_MARGIN: Final = 15.0
_LABEL_WIDTH: Final = 64.0
_VALUE_WIDTH: Final = 116.0
_ROW_HEIGHT: Final = 6.0
_MAX_TABLE_Y: Final = 268.0


def _cp1252_safe(text: str) -> str:
    """Normalize text for CP1252 core PDF fonts without raising encoding errors."""
    cleaned = " ".join(text.replace("\r", " ").replace("\n", " ").split())
    return cleaned.encode("cp1252", errors="replace").decode("cp1252")


def _format_scalar(value: object) -> str | None:
    if isinstance(value, bool):
        return "Sí" if value else "No"
    if isinstance(value, str | int | float):
        text = str(value).strip()
        return _cp1252_safe(text) if text else None
    return None


def _collect_provenance_notes(
    quote: Mapping[str, JsonValue],
    lines: Sequence[Mapping[str, JsonValue]],
) -> tuple[bool, bool]:
    sources: list[str] = []
    quote_src = quote.get("source")
    if isinstance(quote_src, str):
        sources.append(quote_src.lower())
    for line in lines:
        line_src = line.get("source")
        if isinstance(line_src, str):
            sources.append(line_src.lower())
    joined = " ".join(sources)
    has_synthetic = "synthetic_demo" in joined
    has_historical = "adventureworks" in joined or "historical" in joined
    return has_synthetic, has_historical


@final
class _PymePilotPdf(FPDF):
    """A4 document template with PymePilot page-number footer."""

    _footer_label: str

    def __init__(self, footer_label: str) -> None:
        super().__init__(format="A4")
        self._footer_label = _cp1252_safe(footer_label)
        self.core_fonts_encoding = "cp1252"
        self.set_margins(_PAGE_MARGIN, _PAGE_MARGIN, _PAGE_MARGIN)
        self.set_auto_page_break(auto=True, margin=18)
        self.alias_nb_pages()

    @override
    def footer(self) -> None:
        self.set_y(-13)
        self.set_draw_color(203, 213, 225)
        self.line(_PAGE_MARGIN, self.get_y(), 210 - _PAGE_MARGIN, self.get_y())
        self.ln(1.5)
        self.set_font(_FONT, size=8)
        self.set_text_color(100, 116, 139)
        _ = self.cell(
            120,
            5,
            text=self._footer_label,
            new_x=XPos.RIGHT,
            new_y=YPos.TOP,
        )
        _ = self.cell(
            60,
            5,
            text=f"Página {self.page_no()} / {{nb}}",
            align="R",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        self.set_text_color(15, 23, 42)


def _draw_header(pdf: _PymePilotPdf, title: str, badge: str, *, internal: bool) -> None:
    if internal:
        pdf.set_fill_color(30, 41, 59)
    else:
        pdf.set_fill_color(15, 118, 110)
    pdf.set_text_color(255, 255, 255)
    pdf.set_font(_FONT, style="B", size=14)
    _ = pdf.multi_cell(
        0,
        8,
        text=_cp1252_safe(f"PymePilot AI — {title}"),
        fill=True,
        padding=(3, 4, 1, 4),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_font(_FONT, style="B", size=8)
    _ = pdf.multi_cell(
        0,
        5.5,
        text=_cp1252_safe(badge),
        fill=True,
        padding=(0, 4, 3, 4),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_text_color(15, 23, 42)
    pdf.ln(4)


def _draw_notice_box(
    pdf: _PymePilotPdf,
    heading: str,
    body: str,
    *,
    fill_rgb: tuple[int, int, int],
    border_rgb: tuple[int, int, int],
) -> None:
    pdf.set_fill_color(*fill_rgb)
    pdf.set_draw_color(*border_rgb)
    pdf.set_font(_FONT, style="B", size=9)
    _ = pdf.multi_cell(
        0,
        5.5,
        text=_cp1252_safe(heading),
        border="LTR",
        fill=True,
        padding=(2, 3, 1, 3),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.set_font(_FONT, size=9)
    _ = pdf.multi_cell(
        0,
        5,
        text=_cp1252_safe(body),
        border="LBR",
        fill=True,
        padding=(1, 3, 2, 3),
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )
    pdf.ln(3)


def _draw_section_title(pdf: _PymePilotPdf, heading: str) -> None:
    pdf.set_font(_FONT, style="B", size=11)
    pdf.set_text_color(15, 23, 42)
    _ = pdf.cell(0, 7, text=_cp1252_safe(heading), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_draw_color(148, 163, 184)
    pdf.line(_PAGE_MARGIN, pdf.get_y(), 210 - _PAGE_MARGIN, pdf.get_y())
    pdf.ln(2)


def _draw_kv_rows(
    pdf: _PymePilotPdf,
    record: Mapping[str, JsonValue],
    allowed_fields: Sequence[str],
) -> None:
    rendered_any = False
    pdf.set_draw_color(226, 232, 240)
    for field in allowed_fields:
        formatted = _format_scalar(record.get(field))
        if formatted is None:
            continue
        rendered_any = True
        label = _cp1252_safe(FIELD_LABELS.get(field, field))
        if pdf.get_y() > _MAX_TABLE_Y:
            pdf.add_page()
        y_start = pdf.get_y()
        pdf.set_font(_FONT, style="B", size=9.5)
        pdf.set_text_color(51, 65, 85)
        _ = pdf.multi_cell(
            _LABEL_WIDTH,
            _ROW_HEIGHT,
            text=f"{label}:",
            border=0,
            new_x=XPos.RIGHT,
            new_y=YPos.TOP,
        )
        y_after_label = pdf.get_y()
        pdf.set_xy(_PAGE_MARGIN + _LABEL_WIDTH, y_start)
        pdf.set_font(_FONT, size=9.5)
        pdf.set_text_color(15, 23, 42)
        _ = pdf.multi_cell(
            _VALUE_WIDTH,
            _ROW_HEIGHT,
            text=formatted,
            border=0,
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        y_end = max(y_after_label, pdf.get_y())
        pdf.set_y(y_end)
        pdf.line(_PAGE_MARGIN, y_end, 210 - _PAGE_MARGIN, y_end)
    if rendered_any:
        pdf.ln(3)


def _format_structured_entry(entry: str | Mapping[str, JsonValue]) -> str:
    if isinstance(entry, str):
        return _cp1252_safe(entry)
    parts: list[str] = []
    for key, val in entry.items():
        scalar = _format_scalar(val)
        if scalar is not None:
            parts.append(f"{_cp1252_safe(key)}: {scalar}")
    return " | ".join(parts)


def _draw_bullet_section(
    pdf: _PymePilotPdf,
    heading: str,
    entries: Sequence[str | Mapping[str, JsonValue]],
) -> None:
    formatted_lines = [
        line for item in entries if (line := _format_structured_entry(item))
    ]
    if not formatted_lines:
        return
    _draw_section_title(pdf, heading)
    pdf.set_font(_FONT, size=9.5)
    for line in formatted_lines:
        _ = pdf.multi_cell(
            0,
            5.5,
            text=_cp1252_safe(f"- {line}"),
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
    pdf.ln(2.5)


def _render_lines(
    pdf: _PymePilotPdf,
    lines: Sequence[Mapping[str, JsonValue]],
    line_fields: Sequence[str],
) -> None:
    _draw_section_title(pdf, "Detalle de ítems")
    if not lines:
        pdf.set_font(_FONT, style="I", size=9.5)
        _ = pdf.multi_cell(
            0,
            6,
            text="No se adjuntaron líneas de detalle en esta vista.",
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        pdf.ln(3)
        return

    for idx, line in enumerate(lines, start=1):
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(203, 213, 225)
        pdf.set_font(_FONT, style="B", size=9.5)
        _ = pdf.cell(
            0,
            6.5,
            text=_cp1252_safe(f"Ítem #{idx}"),
            border=1,
            fill=True,
            new_x=XPos.LMARGIN,
            new_y=YPos.NEXT,
        )
        _draw_kv_rows(pdf, line, line_fields)


def _render_provenance(
    pdf: _PymePilotPdf,
    quote: Mapping[str, JsonValue],
    lines: Sequence[Mapping[str, JsonValue]],
) -> None:
    has_synthetic, has_historical = _collect_provenance_notes(quote, lines)
    if not has_synthetic and not has_historical:
        return
    notes: list[str] = []
    if has_synthetic:
        prefix = "Incluye ofertas simuladas de demostración (source=synthetic_demo);"
        notes.append(f"{prefix} no equivalen a cotizaciones comerciales reales.")
    if has_historical:
        prefix = "Incluye referencias del catálogo histórico AdventureWorks;"
        notes.append(
            f"{prefix} sus costos y precios históricos no acreditan vigencia actual."
        )
    _draw_notice_box(
        pdf,
        "Aviso de procedencia de datos",
        " ".join(notes),
        fill_rgb=(254, 249, 195),
        border_rgb=(234, 179, 8),
    )


def _render_internal_extras(
    pdf: _PymePilotPdf,
    quote: Mapping[str, JsonValue],
    extras: InternalReportExtras | None,
) -> None:
    resolved_extras = extras if extras is not None else InternalReportExtras()
    resolved_justification = resolved_extras.justification
    if resolved_justification is None:
        raw_just = quote.get("justification")
        if isinstance(raw_just, str) and raw_just.strip():
            resolved_justification = raw_just.strip()
    if resolved_justification:
        _draw_bullet_section(pdf, "Justificación comercial", (resolved_justification,))
    if resolved_extras.constraints:
        _draw_bullet_section(
            pdf, "Restricciones evaluadas", resolved_extras.constraints
        )
    if resolved_extras.alternatives:
        _draw_bullet_section(
            pdf, "Alternativas evaluadas", resolved_extras.alternatives
        )
    merged_assumptions = tuple(DEFAULT_INTERNAL_ASSUMPTIONS) + tuple(
        resolved_extras.assumptions
    )
    _draw_bullet_section(pdf, "Supuestos y límites", merged_assumptions)


def _render(
    title: str,
    quote: Mapping[str, JsonValue],
    lines: Sequence[Mapping[str, JsonValue]],
    *,
    internal: bool,
    extras: InternalReportExtras | None = None,
) -> bytes:
    badge = (
        "USO INTERNO ADMINISTRATIVO — CONFIDENCIAL"
        if internal
        else "DOCUMENTO PÚBLICO PARA CLIENTE"
    )
    footer_label = (
        "PymePilot AI · Informe interno administrativo"
        if internal
        else "PymePilot AI · Cotización comercial pública"
    )
    pdf = _PymePilotPdf(footer_label)
    pdf.add_page()
    _draw_header(pdf, title, badge, internal=internal)
    _render_provenance(pdf, quote, lines)

    fields = PUBLIC_QUOTE_FIELDS + (INTERNAL_QUOTE_FIELDS if internal else ())
    line_fields = PUBLIC_LINE_FIELDS + (INTERNAL_LINE_FIELDS if internal else ())

    _draw_section_title(pdf, "Resumen de cotización")
    _draw_kv_rows(pdf, quote, fields)
    _render_lines(pdf, lines, line_fields)

    if not internal:
        _draw_notice_box(
            pdf,
            "Condición de disponibilidad",
            (
                "La cotización no reserva inventario. La disponibilidad se revalida "
                "al momento de confirmar el pedido."
            ),
            fill_rgb=(240, 253, 250),
            border_rgb=(20, 184, 166),
        )
    else:
        _render_internal_extras(pdf, quote, extras)

    return bytes(pdf.output())


def customer_quote_pdf(
    quote: Mapping[str, JsonValue], lines: Sequence[Mapping[str, JsonValue]]
) -> bytes:
    """Render only explicitly public quote and line fields."""
    return _render("Cotización comercial", quote, lines, internal=False)


def profitability_pdf(
    quote: Mapping[str, JsonValue],
    lines: Sequence[Mapping[str, JsonValue]],
    *,
    extras: InternalReportExtras | None = None,
) -> bytes:
    """Render the administrative financial evidence separately."""
    return _render(
        "Informe interno de rentabilidad estimada",
        quote,
        lines,
        internal=True,
        extras=extras,
    )
