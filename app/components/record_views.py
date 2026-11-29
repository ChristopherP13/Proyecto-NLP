"""User-friendly commercial record formatting without exposing raw JSON."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import TYPE_CHECKING, Final

from app.components.formatting import (
    format_currency_amount,
    friendly_field_label,
    friendly_source,
    friendly_status,
)
from app.services.response_security import JSON_VALUE
from app.services.users import filter_row_for_role
from pydantic import ValidationError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from app.services.admin_contracts import JsonObject, ReadResource
    from app.services.response_security import JsonValue
    from app.services.users import UserRole

JSON_FIELD_TITLES: Final[dict[str, str]] = {
    "especificaciones_json": "Especificaciones del producto",
    "condiciones_json": "Condiciones comerciales",
    "ranking_weights_json": "Criterios de evaluación",
}

SUBKEY_LABELS: Final[dict[str, str]] = {
    "color": "Color",
    "size": "Talla",
    "weight": "Peso",
    "product_line": "Línea",
    "price": "Peso precio",
    "lead_days": "Peso tiempo de entrega",
    "warranty": "Peso garantía",
    "payment_terms": "Condiciones de pago",
    "warranty_terms": "Garantía",
    "notes": "Notas",
}

COLOR_ES: Final[dict[str, str]] = {
    "red": "Rojo",
    "black": "Negro",
    "silver": "Plateado",
    "blue": "Azul",
    "yellow": "Amarillo",
    "white": "Blanco",
}

LINE_ES: Final[dict[str, str]] = {
    "r": "Ruta",
    "m": "Montaña",
    "t": "Turismo",
    "s": "Urbana",
}

TECHNICAL_KEYS: Final[frozenset[str]] = frozenset(
    {"row_number", "source_record_id", "source", "status", "offer_status"}
)

MONEY_KEYS: Final[frozenset[str]] = frozenset(
    {
        "unit_cost",
        "reference_cost",
        "reference_price",
        "sale_total",
        "total",
        "estimated_profit",
        "internal_cost_total",
        "logistics_cost",
        "budget",
    }
)


def _format_subvalue(key: str, val: JsonValue) -> str:
    if isinstance(val, bool):
        return "Sí" if val else "No"
    if isinstance(val, (int, float)) and key in {"price", "lead_days", "warranty"}:
        pct = Decimal(str(val)) * Decimal(100)
        return f"{pct.normalize():f}%"
    text = str(val).strip()
    if key == "color":
        return COLOR_ES.get(text.lower(), text)
    if key == "product_line":
        return LINE_ES.get(text.lower(), text)
    if key == "weight" and text:
        return f"{text} lb"
    return text or "No informado"


def parse_embedded_json(raw: JsonValue) -> dict[str, str] | None:
    """Safely parse JSON object strings into human-readable Spanish attributes."""
    if isinstance(raw, str):
        text = raw.strip()
        if not text.startswith("{"):
            return None
        try:
            parsed = JSON_VALUE.validate_json(text)
        except ValidationError:
            return None
    elif isinstance(raw, dict):
        parsed = raw
    else:
        return None
    if not isinstance(parsed, dict) or not parsed:
        return None
    result: dict[str, str] = {}
    for key, val in parsed.items():
        clean_key = str(key).strip()
        label = SUBKEY_LABELS.get(clean_key, clean_key.replace("_", " ").capitalize())
        result[label] = _format_subvalue(clean_key, val)
    return result or None


def _as_str(value: JsonValue) -> str:
    if value is None:
        return ""
    return str(value).strip()


def record_title_and_subtitle(
    resource: ReadResource, row: JsonObject
) -> tuple[str, str]:
    """Build clean title and secondary reference for a record without key dumps."""
    if resource == "products":
        name = (
            _as_str(row.get("nombre_espanol"))
            or _as_str(row.get("nombre_original"))
            or _as_str(row.get("product_id"))
            or "Producto"
        )
        parts = [_as_str(row.get("product_id")), _as_str(row.get("sku"))]
        subtitle = " · ".join(part for part in parts if part)
        return (name, subtitle)
    if resource == "suppliers":
        name = (
            _as_str(row.get("nombre")) or _as_str(row.get("supplier_id")) or "Proveedor"
        )
        parts = [_as_str(row.get("supplier_id")), _as_str(row.get("pais"))]
        return (name, " · ".join(part for part in parts if part))
    if resource == "offers":
        offer_id = _as_str(row.get("offer_id")) or "Oferta"
        title = f"Oferta {offer_id}"
        parts = [_as_str(row.get("product_id")), _as_str(row.get("source_currency"))]
        return (title, " · ".join(part for part in parts if part))
    if resource == "inventory":
        prod_id = _as_str(row.get("product_id")) or "Inventario"
        qty = _as_str(row.get("quantity"))
        sub = f"{qty} unidades" if qty else ""
        return (f"Producto {prod_id}", sub)
    for id_key in ("quote_id", "order_id", "policy_id", "operation_id"):
        ident = _as_str(row.get(id_key))
        if ident:
            sub = _as_str(row.get("customer_id")) or _as_str(row.get("created_at"))
            return (ident, sub)
    return ("Registro comercial", _as_str(row.get("status")))


MAX_SUMMARY_COLUMNS: Final = 5


def _format_money_amount(amount: Decimal, currency: str) -> str:
    if currency:
        return format_currency_amount(currency, amount)
    text = format(amount, "f")
    sign = "-" if text.startswith("-") else ""
    integer_part, dot, fractional_part = text.removeprefix("-").partition(".")
    return f"{sign}{int(integer_part):,}{dot}{fractional_part} (sin moneda)"


def _format_numeric_cell(key: str, value: JsonValue, row: JsonObject) -> str | None:
    if isinstance(value, bool):
        return None
    if key in MONEY_KEYS:
        try:
            amount = Decimal(str(value))
        except InvalidOperation:
            return str(value)
        currency = _as_str(row.get("source_currency")) or _as_str(
            row.get("currency_code")
        )
        return _format_money_amount(amount, currency)
    if key in {"min_margin", "discount_limit", "estimated_margin"}:
        try:
            pct = Decimal(str(value)) * Decimal(100)
        except InvalidOperation:
            return str(value)
        return f"{pct.normalize():f}%"
    return None


def _format_cell_value(key: str, value: JsonValue, row: JsonObject) -> str:
    if value is None or value == "":
        return "—"
    if key in {"status", "offer_status"} and isinstance(value, str):
        return friendly_status(value)
    if key == "source" and isinstance(value, str):
        label, _ = friendly_source(value)
        return label
    numeric = _format_numeric_cell(key, value, row)
    return numeric if numeric is not None else str(value)


def _summary_row(
    resource: ReadResource, clean_row: JsonObject, role: UserRole
) -> dict[str, str]:
    title, _ = record_title_and_subtitle(resource, clean_row)
    status_raw = _as_str(clean_row.get("status") or clean_row.get("offer_status"))
    src_raw = _as_str(clean_row.get("source"))
    src_label, _ = friendly_source(src_raw) if src_raw else ("Hoja comercial", "green")
    if resource == "products":
        return {
            "ID": _as_str(clean_row.get("product_id")) or "—",
            "Producto": title,
            "SKU": _as_str(clean_row.get("sku")) or "—",
            "Categoría": _as_str(clean_row.get("subcategoria"))
            or _as_str(clean_row.get("categoria"))
            or "—",
            "Estado": friendly_status(status_raw) if status_raw else "—",
        }
    if resource == "offers":
        entry: dict[str, str] = {
            "Oferta": _as_str(clean_row.get("offer_id")) or "—",
            "Producto": _as_str(clean_row.get("product_id")) or "—",
            "Disponibilidad": _as_str(clean_row.get("availability")) or "—",
            "Entrega (días)": _as_str(clean_row.get("lead_days")) or "—",
            "Estado": friendly_status(status_raw) if status_raw else "—",
            "Origen": src_label,
        }
        if role == "admin" and clean_row.get("unit_cost") not in (None, ""):
            entry["Costo unitario"] = _format_cell_value(
                "unit_cost", clean_row.get("unit_cost"), clean_row
            )
        return entry
    if resource == "suppliers":
        return {
            "ID": _as_str(clean_row.get("supplier_id")) or "—",
            "Proveedor": title,
            "País": _as_str(clean_row.get("pais")) or "—",
            "Estado": friendly_status(status_raw) if status_raw else "—",
            "Origen": src_label,
        }
    if resource == "inventory":
        return {
            "Producto": _as_str(clean_row.get("product_id")) or "—",
            "Cantidad": _as_str(clean_row.get("quantity")) or "0",
            "Ubicación": _as_str(clean_row.get("location")) or "—",
            "Estado": friendly_status(status_raw) if status_raw else "—",
        }
    summary: dict[str, str] = {"Registro": title}
    for key, value in clean_row.items():
        if (
            key in TECHNICAL_KEYS
            or key in JSON_FIELD_TITLES
            or len(summary) >= MAX_SUMMARY_COLUMNS
        ):
            continue
        summary[friendly_field_label(key)] = _format_cell_value(key, value, clean_row)
    summary["Estado"] = friendly_status(status_raw) if status_raw else "—"
    return summary


def build_summary_table(
    resource: ReadResource, items: Sequence[JsonObject], role: UserRole
) -> list[dict[str, str]]:
    """Convert raw sheet rows into clean Spanish summary rows filtered by role."""
    return [
        _summary_row(resource, filter_row_for_role(row, role), role) for row in items
    ]


def extract_detail_sections(
    row: JsonObject, role: UserRole
) -> tuple[
    list[tuple[str, str]],
    list[tuple[str, list[tuple[str, str]]]],
    list[tuple[str, str]],
]:
    """Split a filtered record into readable fields, parsed cards, and metadata."""
    filtered = filter_row_for_role(row, role)
    main_fields: list[tuple[str, str]] = []
    parsed_sections: list[tuple[str, list[tuple[str, str]]]] = []
    technical_fields: list[tuple[str, str]] = []

    for key, value in filtered.items():
        if key in TECHNICAL_KEYS:
            if value not in (None, ""):
                technical_fields.append((friendly_field_label(key), str(value)))
            continue
        if key in JSON_FIELD_TITLES or (
            isinstance(value, str) and value.strip().startswith("{")
        ):
            parsed = parse_embedded_json(value)
            if parsed is not None:
                section_title = JSON_FIELD_TITLES.get(key, friendly_field_label(key))
                parsed_sections.append((section_title, list(parsed.items())))
                if value not in (None, ""):
                    technical_fields.append((key, str(value)))
                continue
        if value in (None, ""):
            continue
        main_fields.append(
            (friendly_field_label(key), _format_cell_value(key, value, filtered))
        )
    return main_fields, parsed_sections, technical_fields
