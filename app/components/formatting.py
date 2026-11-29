"""Human-friendly Spanish formatting helpers for the Streamlit CRM."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, Literal

if TYPE_CHECKING:
    from decimal import Decimal

type BadgeColor = Literal["blue", "orange", "green", "gray"]

STATUS_LABELS: Final[dict[str, str]] = {
    "active": "Activo",
    "inactive": "Inactivo",
    "historical": "Histórico",
    "quoted": "Cotizada",
    "accepted": "Aceptada",
    "rejected": "Rechazada",
    "expired": "Vencida",
    "superseded": "Reemplazada",
    "confirmed": "Confirmado",
    "preparing": "En preparación",
    "awaiting_supply": "Esperando proveedor",
    "ready_to_ship": "Listo para envío",
    "shipped": "Enviado",
    "delivered": "Entregado",
    "cancelled": "Cancelado",
}

SOURCE_BADGES: Final[dict[str, tuple[str, BadgeColor]]] = {
    "synthetic_demo": ("Demo sintética", "orange"),
    "adventureworks_original": ("Histórico AdventureWorks", "gray"),
    "adventureworks_derived": ("Histórico AdventureWorks", "gray"),
    "business_sheet": ("Hoja comercial", "green"),
    "external_verified": ("Fuente externa verificada", "blue"),
}

FIELD_LABELS: Final[dict[str, str]] = {
    "product_id": "ID de producto",
    "sku": "SKU",
    "nombre_original": "Nombre original",
    "nombre_espanol": "Nombre en español",
    "nombre": "Nombre",
    "categoria": "Categoría",
    "subcategoria": "Subcategoría",
    "marca": "Marca",
    "descripcion": "Descripción",
    "especificaciones_json": "Especificaciones",
    "reference_cost": "Costo de referencia histórico",
    "reference_price": "Precio de referencia histórico",
    "currency_code": "Moneda",
    "status": "Estado",
    "supplier_id": "ID de proveedor",
    "pais": "País",
    "contacto": "Contacto",
    "contact_source": "Fuente del contacto",
    "condiciones_json": "Condiciones",
    "offer_id": "ID de oferta",
    "unit_cost": "Costo unitario",
    "source_currency": "Moneda de oferta",
    "offer_status": "Estado de oferta",
    "min_qty": "Cantidad mínima (MOQ)",
    "max_qty": "Cantidad máxima",
    "lead_days": "Tiempo de entrega (días)",
    "warranty_months": "Garantía (meses)",
    "availability": "Disponibilidad",
    "availability_source": "Fuente de disponibilidad",
    "reference_date": "Fecha de referencia",
    "valid_from": "Vigente desde",
    "valid_to": "Vigente hasta",
    "quantity": "Cantidad",
    "location": "Ubicación",
    "updated_at": "Última actualización",
    "quote_id": "ID de cotización",
    "order_id": "ID de pedido",
    "customer_id": "ID de cliente",
    "business_date": "Fecha comercial",
    "created_at": "Creado el",
    "sale_total": "Total de venta",
    "total": "Total",
    "estimated_profit": "Utilidad estimada",
    "estimated_margin": "Margen estimado",
    "source": "Fuente",
    "source_record_id": "ID registro origen",
}


def format_currency_amount(currency: str, amount: Decimal) -> str:
    """Format Decimal amounts with exact fractional precision and grouping."""
    text = format(amount, "f")
    sign = "-" if text.startswith("-") else ""
    unsigned = text.removeprefix("-")
    integer_part, dot, fractional_part = unsigned.partition(".")
    grouped_int = f"{int(integer_part):,}"
    clean_currency = currency.strip() or "COP"
    return f"{clean_currency} {sign}${grouped_int}{dot}{fractional_part}"


def friendly_status(status: str) -> str:
    """Translate technical workflow status codes into plain Spanish labels."""
    return STATUS_LABELS.get(status.strip(), status)


def friendly_source(source: str) -> tuple[str, BadgeColor]:
    """Map technical provenance tags to readable labels and badge colors."""
    clean = source.strip()
    if clean in SOURCE_BADGES:
        return SOURCE_BADGES[clean]
    return (clean or "No informada", "blue")


def friendly_field_label(key: str) -> str:
    """Return a clear Spanish label for commercial record columns."""
    clean = key.strip()
    if clean in FIELD_LABELS:
        return FIELD_LABELS[clean]
    return clean.replace("_", " ").capitalize()
