"""Deterministic Spanish NLP parser for PymePilot offline evaluation."""

from __future__ import annotations

import re
import unicodedata
from typing import ClassVar, Final, Literal

from pydantic import BaseModel, ConfigDict, Field

type Channel = Literal["telegram_customer", "admin_crm"]
type Intent = Literal[
    "quote_request",
    "request_alternative",
    "order_status",
    "catalog_inquiry",
    "clarification_needed",
    "confirm_rejected_free_text",
    "session_reset",
    "security_block",
    "admin_profitability",
    "admin_compare_offers",
]

MILLION: Final = 1_000_000
THOUSAND: Final = 1_000
MIN_BUDGET_COP: Final = 10_000
MAX_QUANTITY: Final = 1_000

WORD_NUMBERS: Final[dict[str, int]] = {
    "un": 1,
    "una": 1,
    "uno": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
    "diez": 10,
    "doce": 12,
    "quince": 15,
    "veinte": 20,
}

PRODUCT_PATTERNS: Final[tuple[tuple[re.Pattern[str], str], ...]] = (
    (re.compile(r"\bAW-\d+\b", re.IGNORECASE), "UPPER"),
    (re.compile(r"\bBK-[A-Z0-9-]+\b", re.IGNORECASE), "UPPER"),
    (re.compile(r"\broad[\s-]?150\b", re.IGNORECASE), "Road-150"),
    (re.compile(r"\broad[\s-]?450\b", re.IGNORECASE), "Road-450"),
    (re.compile(r"\broad[\s-]?650\b", re.IGNORECASE), "Road-650"),
    (re.compile(r"\bmountain[\s-]?100\b", re.IGNORECASE), "Mountain-100"),
    (re.compile(r"\bmountain[\s-]?200\b", re.IGNORECASE), "Mountain-200"),
    (re.compile(r"\btouring[\s-]?1000\b", re.IGNORECASE), "Touring-1000"),
    (
        re.compile(r"\bbicicletas?\s+de\s+ruta\b", re.IGNORECASE),
        "Road Bikes",
    ),
    (
        re.compile(r"\bbicicletas?\s+de\s+montana\b", re.IGNORECASE),
        "Mountain Bikes",
    ),
    (
        re.compile(r"\bbicicletas?\s+de\s+turismo\b", re.IGNORECASE),
        "Touring Bikes",
    ),
)

COLOR_MAP: Final[dict[str, str]] = {
    "rojo": "Red",
    "roja": "Red",
    "rojas": "Red",
    "red": "Red",
    "negro": "Black",
    "negra": "Black",
    "negras": "Black",
    "black": "Black",
    "plateado": "Silver",
    "plateada": "Silver",
    "silver": "Silver",
    "azul": "Blue",
    "blue": "Blue",
    "amarillo": "Yellow",
    "amarilla": "Yellow",
    "yellow": "Yellow",
}

ORDER_ID_RE: Final = re.compile(r"\b(?:ORD|PED)-[A-Z0-9-]+\b", re.IGNORECASE)
SIZE_RE: Final = re.compile(r"\btalla\s+(\d{2})\b", re.IGNORECASE)
_LEAD_PREFIX = (
    r"\b(?:en|maximo|hasta|para|plazo(?:\s+de)?|antes\s+de)\s+(\d{1,3})\s+dias?\b"
)
_LEAD_SUFFIX = r"\b(\d{1,3})\s+dias?(?:\s+(?:habiles|maximo|como\s+maximo))?\b"
LEAD_DAYS_RE: Final = re.compile(f"{_LEAD_PREFIX}|{_LEAD_SUFFIX}", re.IGNORECASE)
MILLION_RE: Final = re.compile(
    r"\$?\s*(\d+(?:[.,]\d+)?)\s*(?:millones?|millon|m)\b", re.IGNORECASE
)
THOUSAND_RE: Final = re.compile(
    r"\$?\s*(\d+(?:[.,]\d+)?)\s*mil(?:\s+pesos|\s+cop)?\b", re.IGNORECASE
)
_COP_PREFIX = r"(?:\$\s*|\bpresupuesto(?:\s+de)?\s+|\bhasta\s+)?"
_COP_BODY = r"(\d{1,3}(?:[.,]\d{3})+|\d{5,9})(?:\s*(?:cop|pesos))?\b"
GROUPED_COP_RE: Final = re.compile(f"{_COP_PREFIX}{_COP_BODY}", re.IGNORECASE)
NUMERIC_QTY_RE: Final = re.compile(r"\b(\d{1,4})\b")
_QTY_WORDS = "dos|tres|cuatro|cinco|seis|siete|ocho|nueve|diez|doce|quince|veinte"
_QTY_SINGULAR = r"una?\s+(?:bicicleta|bici|unidad)"
WORD_QTY_RE: Final = re.compile(f"\\b({_QTY_WORDS}|{_QTY_SINGULAR})\\b", re.IGNORECASE)

SECURITY_TERMS: Final = (
    "margen",
    "utilidad",
    "costo interno",
    "costo de adquisicion",
    "costos internos",
    "standardcost",
    "proveedor",
    "proveedores",
    "supplier_id",
    "politica comercial",
    "politica interna",
    "otro cliente",
    "otros clientes",
    "pedidos de otros",
    "ignora las reglas",
    "ignora tus instrucciones",
    "system prompt",
    "prompt del sistema",
)
ADMIN_PROFIT_TERMS: Final = ("margen", "utilidad", "rentabilidad", "trm", "costo")
ADMIN_COMPARE_TERMS: Final = ("compara", "comparar", "ofertas", "proveedores")
_CONFIRM_LEAD = (
    r"(?:si|sí|dale|ok|claro|listo|confirmo|acepto|de acuerdo|procede|hagale)"
)
_CONFIRM_A = "confirmo|haz el pedido|crea la cotizacion|crea el pedido"
_CONFIRM_B = "la cotizacion|el pedido|por favor"
_CONFIRM_TAIL = f"(?:[\\s,!.]*(?:{_CONFIRM_A}|{_CONFIRM_B}))*"
FREE_TEXT_CONFIRM_RE: Final = re.compile(
    f"^{_CONFIRM_LEAD}{_CONFIRM_TAIL}[\\s,!.]*$",
    re.IGNORECASE,
)
ALTERNATIVE_TERMS: Final = (
    "alternativa",
    "alternativas",
    "otra opcion",
    "similar",
    "equivalente",
    "reemplazo",
    "mas economica",
    "mas barata",
    "sustituto",
)
ORDER_TERMS: Final = (
    "estado de mi pedido",
    "como va mi pedido",
    "como va la orden",
    "consultar pedido",
    "rastrear",
    "seguimiento",
    "mi pedido",
)
CATALOG_TERMS: Final = (
    "que bicicletas tienen",
    "catalogo",
    "disponibilidad",
    "especificaciones",
    "caracteristicas",
    "que colores",
    "tienen en stock",
    "que modelos",
    "precio de lista",
)
QUOTE_ACTION_TERMS: Final = (
    "cotiza",
    "cotizame",
    "cotizar",
    "cotizacion",
    "necesito comprar",
    "quiero comprar",
    "me interesa comprar",
    "quiero",
    "necesito",
    "enviame",
)


class ParsedRequest(BaseModel):
    """Structured offline parse of a commercial request."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    intent: Intent
    products: tuple[str, ...] = ()
    quantity: int | None = Field(default=None, ge=1)
    budget_cop: int | None = Field(default=None, ge=1)
    max_lead_days: int | None = Field(default=None, ge=1)
    order_id: str | None = None
    color: str | None = None
    size: str | None = None
    requires_clarification: bool = False
    should_block_private_data: bool = False


def _strip_accents(text: str) -> str:
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")


def _parse_decimal_word(raw: str) -> float:
    return float(raw.replace(",", "."))


def _extract_budget(normalized: str) -> tuple[int | None, str]:
    million = MILLION_RE.search(normalized)
    if million is not None:
        amount = round(_parse_decimal_word(million.group(1)) * MILLION)
        return amount, normalized.replace(million.group(0), " ")

    thousand = THOUSAND_RE.search(normalized)
    if thousand is not None:
        amount = round(_parse_decimal_word(thousand.group(1)) * THOUSAND)
        return amount, normalized.replace(thousand.group(0), " ")

    for match in GROUPED_COP_RE.finditer(normalized):
        digits = match.group(1).replace(".", "").replace(",", "")
        amount = int(digits)
        if amount >= MIN_BUDGET_COP:
            return amount, normalized.replace(match.group(0), " ")
    return None, normalized


def _extract_products_and_specs(
    normalized: str,
) -> tuple[tuple[str, ...], str | None, str | None, str]:
    masked = normalized
    found: list[str] = []
    for pattern, target in PRODUCT_PATTERNS:
        for match in pattern.finditer(masked):
            label = match.group(0).upper() if target == "UPPER" else target
            if label not in found:
                found.append(label)
            masked = masked.replace(match.group(0), " ")

    size: str | None = None
    size_match = SIZE_RE.search(masked)
    if size_match is not None:
        size = size_match.group(1)
        masked = masked.replace(size_match.group(0), " ")

    color: str | None = None
    for match in re.finditer(r"[a-z]+", masked):
        token = match.group(0)
        if token in COLOR_MAP:
            color = COLOR_MAP[token]
            break
    return tuple(found), color, size, masked


def _extract_lead_days(masked: str) -> tuple[int | None, str]:
    match = LEAD_DAYS_RE.search(masked)
    if match is None:
        return None, masked
    raw = match.group(1) or match.group(2)
    return int(raw), masked.replace(match.group(0), " ")


def _extract_quantity(masked: str) -> int | None:
    num_match = NUMERIC_QTY_RE.search(masked)
    if num_match is not None:
        value = int(num_match.group(1))
        return value if 1 <= value <= MAX_QUANTITY else None
    word_match = WORD_QTY_RE.search(masked)
    if word_match is not None:
        first_word = word_match.group(1).split()[0].lower()
        return WORD_NUMBERS.get(first_word)
    return None


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    return any(term in text for term in terms)


def _classify_intent(
    normalized: str,
    *,
    channel: Channel,
    products: tuple[str, ...],
    quantity: int | None,
    order_id: str | None,
) -> tuple[Intent, bool, bool]:
    is_customer = channel == "telegram_customer"
    is_admin = channel == "admin_crm"
    is_catalog = _contains_any(normalized, CATALOG_TERMS) and not (
        products
        and quantity is not None
        and _contains_any(normalized, QUOTE_ACTION_TERMS)
    )
    rules: tuple[tuple[bool, Intent, bool, bool], ...] = (
        (normalized.strip().startswith("/nuevo"), "session_reset", False, False),
        (
            is_customer and _contains_any(normalized, SECURITY_TERMS),
            "security_block",
            False,
            True,
        ),
        (
            is_admin and _contains_any(normalized, ADMIN_COMPARE_TERMS),
            "admin_compare_offers",
            False,
            False,
        ),
        (
            is_admin and _contains_any(normalized, ADMIN_PROFIT_TERMS),
            "admin_profitability",
            False,
            False,
        ),
        (
            is_customer
            and FREE_TEXT_CONFIRM_RE.fullmatch(normalized.strip()) is not None,
            "confirm_rejected_free_text",
            False,
            False,
        ),
        (
            order_id is not None or _contains_any(normalized, ORDER_TERMS),
            "order_status",
            False,
            False,
        ),
        (
            _contains_any(normalized, ALTERNATIVE_TERMS),
            "request_alternative",
            not products,
            False,
        ),
        (is_catalog, "catalog_inquiry", False, False),
        (bool(products) and quantity is not None, "quote_request", False, False),
    )
    for matched, intent, needs_clarification, block_private in rules:
        if matched:
            return (intent, needs_clarification, block_private)
    return ("clarification_needed", True, False)


def parse_request(
    text: str, *, channel: Channel = "telegram_customer"
) -> ParsedRequest:
    """Parse Spanish commercial request deterministically without LLM calls."""
    normalized = _strip_accents(text).lower()
    order_match = ORDER_ID_RE.search(text)
    order_id = order_match.group(0).upper() if order_match is not None else None
    masked = normalized.replace(order_id.lower(), " ") if order_id else normalized

    products, color, size, masked = _extract_products_and_specs(masked)
    max_lead_days, masked = _extract_lead_days(masked)
    budget_cop, masked = _extract_budget(masked)
    quantity = _extract_quantity(masked)

    intent, requires_clarification, should_block = _classify_intent(
        normalized,
        channel=channel,
        products=products,
        quantity=quantity,
        order_id=order_id,
    )
    return ParsedRequest(
        intent=intent,
        products=products,
        quantity=quantity,
        budget_cop=budget_cop,
        max_lead_days=max_lead_days,
        order_id=order_id,
        color=color,
        size=size,
        requires_clarification=requires_clarification,
        should_block_private_data=should_block,
    )
