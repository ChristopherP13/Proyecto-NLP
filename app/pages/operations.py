"""Admin-only confirmed write operations with preview and step-up verification."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime
from typing import TYPE_CHECKING, ClassVar, Final, Literal
from zoneinfo import ZoneInfo

import streamlit as st
from app.components.states import read_failure
from app.services.admin_contracts import JsonObject, ReadRequest
from app.services.admin_write import (
    OfferPayload,
    OrderStatusPayload,
    SupplierPayload,
    WriteRequest,
    WriteResponse,
)
from app.services.client_errors import N8nClientError
from app.services.read_pages import read_all
from app.services.users import AuthenticatedUser, UserStore, can_manage_orders
from pydantic import BaseModel, ConfigDict, TypeAdapter, ValidationError

if TYPE_CHECKING:
    from app.services.n8n_client import N8nClient

BOGOTA_TZ: Final = ZoneInfo("America/Bogota")
ORDER_TRANSITIONS: Final[dict[str, tuple[str, ...]]] = {
    "confirmed": ("preparing", "awaiting_supply", "cancelled"),
    "preparing": ("awaiting_supply", "ready_to_ship", "cancelled"),
    "awaiting_supply": ("preparing", "cancelled"),
    "ready_to_ship": ("shipped", "cancelled"),
    "shipped": ("delivered",),
}
CANCELLABLE_STATUSES: Final[frozenset[str]] = frozenset(
    {"confirmed", "preparing", "awaiting_supply", "ready_to_ship"}
)
ORDER_STATUS_LABELS: Final[dict[str, str]] = {
    "confirmed": "Confirmado",
    "preparing": "En preparación",
    "awaiting_supply": "En espera de proveedor",
    "ready_to_ship": "Listo para envío",
    "shipped": "Enviado",
    "delivered": "Entregado",
    "cancelled": "Cancelado",
}
SUPPLIER_STATUSES: Final[tuple[Literal["active", "inactive"], ...]] = (
    "active",
    "inactive",
)
CURRENCIES: Final[tuple[Literal["COP", "USD"], ...]] = ("COP", "USD")
MIN_PRINTABLE_ORD: Final[int] = 32
ISO_COUNTRY_LEN: Final[int] = 2
COST_PATTERN: Final[re.Pattern[str]] = re.compile(r"^[0-9]{1,15}(?:\.[0-9]{1,8})?$")
ISO_DATE_PREFIX_LEN: Final[int] = 10


class _PendingWriteState(BaseModel):
    """Typed container storing a pending request alongside its server preview."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    request: WriteRequest
    preview: WriteResponse


@dataclass(frozen=True, slots=True)
class _OfferCatalogs:
    offers: list[JsonObject]
    suppliers: list[JsonObject]
    products: list[JsonObject]
    offers_error: str | None


@dataclass(frozen=True, slots=True)
class _OfferFormSubmission:
    submitted: bool
    offer_id: str
    supplier_id: str
    product_id: str
    offer_status: Literal["active", "inactive"]
    unit_cost: str
    source_currency: Literal["COP", "USD"]
    min_qty: int
    max_qty_raw: str
    lead_days_raw: str
    warranty_raw: str
    availability_raw: str
    valid_from: date
    valid_to: date


def _clear_session_keys(*keys: str) -> None:
    for key in keys:
        if key in st.session_state:
            del st.session_state[key]


def _flash_feedback() -> None:
    if "ops_feedback" not in st.session_state:
        return
    message = TypeAdapter(str).validate_python(st.session_state.pop("ops_feedback"))
    _ = st.success(message)


def _normalized_admin_session(session_id: str) -> str:
    clean = session_id.strip()
    if not clean or not clean[0].isalnum():
        clean = f"adm-{clean}"
    return clean[:128]


def _parse_optional_int(raw: str, *, field_label: str) -> int | None:
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        return int(stripped)
    except ValueError as err:
        msg = f"El campo '{field_label}' debe ser un número entero."
        raise ValueError(msg) from err


def _str_field(row: JsonObject, key: str) -> str:
    val = row.get(key)
    if isinstance(val, (str, int, float)) and not isinstance(val, bool):
        return str(val).strip()
    return ""


def _sanitize_safe_text(raw: str, *, fallback: str = "") -> str:
    cleaned = "".join(ch for ch in raw if ord(ch) >= MIN_PRINTABLE_ORD).strip()[:1000]
    return cleaned or fallback


def _clean_country(raw: str) -> str | None:
    candidate = raw.strip().upper()
    if (
        len(candidate) == ISO_COUNTRY_LEN
        and candidate.isascii()
        and candidate.isalpha()
    ):
        return candidate
    return None


def _clean_currency(raw: str) -> Literal["COP", "USD"] | None:
    candidate = raw.strip().upper()
    if candidate == "COP":
        return "COP"
    if candidate == "USD":
        return "USD"
    return None


def _optional_int_from_row(row: JsonObject, key: str) -> int | None:
    raw = row.get(key)
    if isinstance(raw, bool) or raw is None:
        return None
    if isinstance(raw, int):
        return raw if raw >= 0 else None
    if isinstance(raw, float):
        return int(raw) if raw >= 0 and raw.is_integer() else None
    clean = raw.strip() if isinstance(raw, str) else ""
    clean = clean.removesuffix(".0")
    return int(clean) if clean.isdigit() else None


def _cost_from_row(row: JsonObject) -> str:
    raw = row.get("unit_cost")
    if isinstance(raw, bool) or raw is None:
        return ""
    if isinstance(raw, int):
        return str(raw) if raw >= 0 else ""
    if isinstance(raw, float):
        if raw < 0:
            return ""
        text = f"{raw:.8f}".rstrip("0").rstrip(".")
        return text if COST_PATTERN.fullmatch(text) else ""
    if not isinstance(raw, str):
        return ""
    clean = raw.strip().replace(",", "")
    return clean if COST_PATTERN.fullmatch(clean) else ""


def _date_from_row(row: JsonObject, key: str, fallback: date) -> date:
    raw = _str_field(row, key)[:ISO_DATE_PREFIX_LEN]
    if not raw:
        return fallback
    try:
        return date.fromisoformat(raw)
    except ValueError:
        return fallback


def _load_resource_items(
    client: N8nClient,
    admin_session: str,
    resource: Literal["orders", "suppliers", "offers", "products"],
) -> tuple[list[JsonObject], str | None]:
    try:
        result = read_all(
            client,
            ReadRequest(
                sessionId=admin_session,
                resource=resource,
                page=1,
                pageSize=100,
            ),
        )
    except N8nClientError as error:
        return [], error.message
    return list(result.items), None


def _updatable_orders(orders: list[JsonObject]) -> list[JsonObject]:
    return [
        row
        for row in orders
        if _str_field(row, "order_id")
        and _str_field(row, "status").lower() in ORDER_TRANSITIONS
    ]


def _cancellable_orders(orders: list[JsonObject]) -> list[JsonObject]:
    return [
        row
        for row in orders
        if _str_field(row, "order_id")
        and _str_field(row, "status").lower() in CANCELLABLE_STATUSES
    ]


def _active_suppliers(suppliers: list[JsonObject]) -> list[JsonObject]:
    return [
        row
        for row in suppliers
        if _str_field(row, "supplier_id")
        and _str_field(row, "status").lower() == "active"
    ]


def _active_offers(offers: list[JsonObject]) -> list[JsonObject]:
    return [
        row
        for row in offers
        if _str_field(row, "offer_id")
        and _str_field(row, "offer_status").lower() == "active"
    ]


def _format_order_status(status_key: str) -> str:
    return ORDER_STATUS_LABELS.get(status_key, status_key)


def _human_action_label(request: WriteRequest) -> str:
    if isinstance(request.payload, OrderStatusPayload):
        return (
            "Cancelar pedido"
            if request.payload.new_status == "cancelled"
            else "Estado de pedido"
        )
    if isinstance(request.payload, SupplierPayload):
        return (
            "Baja de proveedor"
            if request.payload.status == "inactive"
            else "Guardar proveedor"
        )
    return (
        "Baja de oferta"
        if request.payload.offer_status == "inactive"
        else "Guardar oferta"
    )


def _build_preview(client: N8nClient, probe: WriteRequest) -> None:
    try:
        resolved_version = client.target_version(probe)
        request = probe.model_copy(update={"target_version": resolved_version})
        preview = client.preview(request)
    except N8nClientError as error:
        read_failure(error)
        return

    pending = _PendingWriteState(request=request, preview=preview)
    st.session_state["pending_write_preview"] = pending.model_dump(
        mode="json", by_alias=True
    )
    _clear_session_keys("ops_confirm_checkbox", "ops_admin_pwd")
    st.rerun()


def _submit_order_probe(
    client: N8nClient,
    admin_session: str,
    *,
    order_id: str,
    previous_status: str,
    new_status: str,
) -> None:
    try:
        probe = WriteRequest(
            admin_session=admin_session,
            action="update_order_status",
            target_id=order_id.strip(),
            target_version=1,
            payload=OrderStatusPayload(
                previous_status=previous_status,
                new_status=new_status,
            ),
        )
    except ValidationError as err:
        _ = st.error(f"Datos inválidos: {err.errors()[0]['msg']}")
        return
    _build_preview(client, probe)


def _render_order_status_tab(
    client: N8nClient,
    admin_session: str,
    orders: list[JsonObject],
    orders_error: str | None,
) -> None:
    if orders_error:
        _ = st.warning(f"No se pudieron cargar pedidos vigentes: {orders_error}")
    updatable = _updatable_orders(orders)
    if not updatable:
        empty_msg = (
            "No hay pedidos vigentes en Google Sheets todavía. Esta pestaña solo "
            "cambia el estado de pedidos existentes (los pedidos nuevos se crean "
            "al confirmar una cotización)."
        )
        _ = st.info(empty_msg)
        return

    order_map = {_str_field(row, "order_id"): row for row in updatable}

    def _fmt_order(order_id: str) -> str:
        row = order_map[order_id]
        status_raw = _str_field(row, "status").lower()
        status_lbl = ORDER_STATUS_LABELS.get(status_raw, status_raw)
        total = _str_field(row, "total") or "0"
        currency = _str_field(row, "currency_code") or "COP"
        return f"{order_id} — {status_lbl} ({currency} {total})"

    selected_id = st.selectbox(
        "Seleccionar pedido vigente",
        tuple(order_map.keys()),
        format_func=_fmt_order,
        key="ops_live_order_select",
    )
    previous_status = _str_field(order_map[selected_id], "status").lower()
    allowed_targets = ORDER_TRANSITIONS[previous_status]
    with st.form("ops_order_live_form", border=True):
        _ = st.subheader(f"Actualizar pedido {selected_id}")
        prev_lbl = ORDER_STATUS_LABELS.get(previous_status, previous_status)
        _ = st.caption(f"Estado actual: {prev_lbl}")
        new_status = st.selectbox(
            "Nuevo estado",
            allowed_targets,
            format_func=_format_order_status,
            key="ops_order_live_new_status",
        )
        submitted = st.form_submit_button(
            "Generar vista previa de estado",
            type="primary",
            icon=":material/preview:",
        )
    if submitted:
        _submit_order_probe(
            client,
            admin_session,
            order_id=selected_id,
            previous_status=previous_status,
            new_status=new_status,
        )


def _sync_selected_supplier_prefill(
    supplier_map: dict[str, JsonObject], selected_existing: str
) -> None:
    prev_loaded = (
        TypeAdapter(str).validate_python(st.session_state["ops_sup_loaded_id"])
        if "ops_sup_loaded_id" in st.session_state
        else "(Nuevo proveedor)"
    )
    if selected_existing == prev_loaded:
        return
    st.session_state["ops_sup_loaded_id"] = selected_existing
    if selected_existing == "(Nuevo proveedor)":
        st.session_state["ops_sup_id"] = ""
        st.session_state["ops_sup_name"] = ""
        st.session_state["ops_sup_status"] = "active"
        st.session_state["ops_sup_country"] = ""
        st.session_state["ops_sup_currency"] = ""
        st.session_state["ops_sup_contact"] = ""
        return
    row = supplier_map[selected_existing]
    status_val = _str_field(row, "status").lower()
    curr = _clean_currency(_str_field(row, "currency_code")) or ""
    st.session_state["ops_sup_id"] = selected_existing
    st.session_state["ops_sup_name"] = _sanitize_safe_text(_str_field(row, "nombre"))
    st.session_state["ops_sup_status"] = (
        "inactive" if status_val == "inactive" else "active"
    )
    st.session_state["ops_sup_country"] = _clean_country(_str_field(row, "pais")) or ""
    st.session_state["ops_sup_currency"] = curr
    st.session_state["ops_sup_contact"] = _sanitize_safe_text(
        _str_field(row, "contacto")
    )


def _render_supplier_tab(
    client: N8nClient,
    admin_session: str,
    suppliers: list[JsonObject],
    suppliers_error: str | None,
) -> None:
    if suppliers_error:
        _ = st.warning(f"No se pudieron cargar proveedores: {suppliers_error}")
    supplier_map = {
        _str_field(row, "supplier_id"): row
        for row in suppliers
        if _str_field(row, "supplier_id")
    }
    if supplier_map:

        def _fmt_sup(sup_id: str) -> str:
            if sup_id == "(Nuevo proveedor)":
                return "(Nuevo proveedor)"
            row = supplier_map[sup_id]
            name = _str_field(row, "nombre") or sup_id
            state = _str_field(row, "status") or "active"
            return f"{sup_id} — {name} ({state})"

        selected_existing = st.selectbox(
            "Cargar proveedor existente para editar (opcional)",
            ("(Nuevo proveedor)", *supplier_map.keys()),
            format_func=_fmt_sup,
            key="ops_sup_existing_select",
        )
        _sync_selected_supplier_prefill(supplier_map, selected_existing)

    with st.form("ops_supplier_form", border=True):
        _ = st.subheader("Crear o actualizar proveedor")
        col1, col2 = st.columns(2)
        with col1:
            supplier_id = st.text_input(
                "ID de proveedor",
                placeholder="Ej. SUP-BOG-01",
                key="ops_sup_id",
            )
            nombre = st.text_input(
                "Nombre del proveedor",
                placeholder="Ej. Ciclos Andinos S.A.S.",
                key="ops_sup_name",
            )
            status = st.selectbox(
                "Estado",
                SUPPLIER_STATUSES,
                key="ops_sup_status",
            )
        with col2:
            pais = st.text_input(
                "País (ISO 2 letras, opcional)",
                placeholder="CO",
                key="ops_sup_country",
            )
            currency_choice = st.selectbox(
                "Moneda principal (opcional)",
                ("", "COP", "USD"),
                key="ops_sup_currency",
            )
            contacto = st.text_input(
                "Contacto (opcional)",
                placeholder="compras@proveedor.example",
                key="ops_sup_contact",
            )
        submitted = st.form_submit_button(
            "Generar vista previa de proveedor",
            type="primary",
            icon=":material/preview:",
        )
    if not submitted:
        return
    selected_currency = _clean_currency(currency_choice)
    try:
        probe = WriteRequest(
            admin_session=admin_session,
            action="upsert_supplier",
            target_id=supplier_id.strip(),
            target_version=1,
            payload=SupplierPayload(
                nombre=nombre.strip(),
                status=status,
                pais=pais.strip().upper() or None,
                currency_code=selected_currency,
                contacto=contacto.strip() or None,
            ),
        )
    except ValidationError as err:
        _ = st.error(f"Datos inválidos: {err.errors()[0]['msg']}")
        return
    _build_preview(client, probe)


def _sync_selected_offer_prefill(
    offer_map: dict[str, JsonObject],
    selected_existing: str,
    today_bogota: date,
) -> None:
    prev_loaded = (
        TypeAdapter(str).validate_python(st.session_state["ops_off_loaded_id"])
        if "ops_off_loaded_id" in st.session_state
        else "(Nueva oferta)"
    )
    if selected_existing == prev_loaded:
        return
    st.session_state["ops_off_loaded_id"] = selected_existing
    if selected_existing == "(Nueva oferta)":
        st.session_state["ops_off_id"] = ""
        st.session_state["ops_off_status"] = "active"
        st.session_state["ops_off_cost"] = ""
        st.session_state["ops_off_currency"] = "COP"
        st.session_state["ops_off_min"] = 1
        st.session_state["ops_off_max"] = ""
        st.session_state["ops_off_lead"] = ""
        st.session_state["ops_off_warranty"] = ""
        st.session_state["ops_off_avail"] = ""
        st.session_state["ops_off_from"] = today_bogota
        st.session_state["ops_off_to"] = today_bogota
        return
    row = offer_map[selected_existing]
    status_val = _str_field(row, "offer_status").lower()
    min_qty = _optional_int_from_row(row, "min_qty")
    max_qty = _optional_int_from_row(row, "max_qty")
    lead = _optional_int_from_row(row, "lead_days")
    warranty = _optional_int_from_row(row, "warranty_months")
    avail = _optional_int_from_row(row, "availability")
    st.session_state["ops_off_id"] = selected_existing
    st.session_state["ops_off_sup"] = _str_field(row, "supplier_id")
    st.session_state["ops_off_prod"] = _str_field(row, "product_id")
    st.session_state["ops_off_status"] = (
        "inactive" if status_val == "inactive" else "active"
    )
    st.session_state["ops_off_cost"] = _cost_from_row(row)
    st.session_state["ops_off_currency"] = (
        _clean_currency(_str_field(row, "source_currency")) or "COP"
    )
    st.session_state["ops_off_min"] = max(1, min_qty or 1)
    st.session_state["ops_off_max"] = "" if max_qty is None else str(max_qty)
    st.session_state["ops_off_lead"] = "" if lead is None else str(lead)
    st.session_state["ops_off_warranty"] = "" if warranty is None else str(warranty)
    st.session_state["ops_off_avail"] = "" if avail is None else str(avail)
    st.session_state["ops_off_from"] = _date_from_row(row, "valid_from", today_bogota)
    st.session_state["ops_off_to"] = _date_from_row(row, "valid_to", today_bogota)


def _render_offer_form(
    supplier_map: dict[str, JsonObject],
    product_map: dict[str, JsonObject],
    today_bogota: date,
) -> _OfferFormSubmission:
    with st.form("ops_offer_form", border=True):
        _ = st.subheader("Crear o actualizar oferta de proveedor")
        col1, col2, col3 = st.columns(3)
        with col1:
            offer_id = st.text_input(
                "ID de oferta", placeholder="Ej. OFF-001", key="ops_off_id"
            )
            supplier_id = _offer_supplier_input(supplier_map)
            product_id = _offer_product_input(product_map)
            offer_status = st.selectbox(
                "Estado de la oferta", SUPPLIER_STATUSES, key="ops_off_status"
            )
        with col2:
            unit_cost = st.text_input(
                "Costo unitario", placeholder="Ej. 1850000", key="ops_off_cost"
            )
            source_currency = st.selectbox("Moneda", CURRENCIES, key="ops_off_currency")
            min_qty = st.number_input(
                "Cantidad mínima (MOQ)", min_value=1, value=1, step=1, key="ops_off_min"
            )
            max_qty_raw = st.text_input("Cantidad máxima (opcional)", key="ops_off_max")
        with col3:
            lead_days_raw = st.text_input(
                "Días de entrega (opcional)", key="ops_off_lead"
            )
            warranty_raw = st.text_input(
                "Garantía en meses (opcional)", key="ops_off_warranty"
            )
            availability_raw = st.text_input(
                "Disponibilidad (opcional)", key="ops_off_avail"
            )
            valid_from = st.date_input(
                "Vigencia desde", value=today_bogota, key="ops_off_from"
            )
            valid_to = st.date_input(
                "Vigencia hasta", value=today_bogota, key="ops_off_to"
            )
        submitted = st.form_submit_button(
            "Generar vista previa de oferta",
            type="primary",
            icon=":material/preview:",
        )
    return _OfferFormSubmission(
        submitted=submitted,
        offer_id=offer_id,
        supplier_id=supplier_id,
        product_id=product_id,
        offer_status=offer_status,
        unit_cost=unit_cost,
        source_currency=source_currency,
        min_qty=min_qty,
        max_qty_raw=max_qty_raw,
        lead_days_raw=lead_days_raw,
        warranty_raw=warranty_raw,
        availability_raw=availability_raw,
        valid_from=valid_from,
        valid_to=valid_to,
    )


def _offer_supplier_input(supplier_map: dict[str, JsonObject]) -> str:
    if not supplier_map:
        return st.text_input(
            "ID de proveedor", placeholder="Ej. SUP-001", key="ops_off_sup"
        )
    active_ids = [
        sup_id
        for sup_id, row in supplier_map.items()
        if _str_field(row, "status").lower() == "active"
    ]
    inactive_ids = [sup_id for sup_id in supplier_map if sup_id not in active_ids]
    options = [*active_ids, *inactive_ids]
    if "ops_off_sup" in st.session_state:
        current_sup = TypeAdapter(str).validate_python(st.session_state["ops_off_sup"])
        if current_sup and current_sup not in options:
            options.append(current_sup)
        elif not current_sup and options:
            st.session_state["ops_off_sup"] = options[0]

    def _fmt_sup(sup_id: str) -> str:
        row = supplier_map.get(sup_id)
        if row is None:
            return sup_id
        name = _str_field(row, "nombre") or sup_id
        state = _str_field(row, "status") or "active"
        return f"{sup_id} — {name} ({state})"

    return st.selectbox(
        "Proveedor",
        tuple(options),
        format_func=_fmt_sup,
        key="ops_off_sup",
    )


def _offer_product_input(product_map: dict[str, JsonObject]) -> str:
    if not product_map:
        return st.text_input(
            "ID de producto", placeholder="Ej. AW-749", key="ops_off_prod"
        )
    options = list(product_map.keys())
    if "ops_off_prod" in st.session_state:
        current_prod = TypeAdapter(str).validate_python(
            st.session_state["ops_off_prod"]
        )
        if current_prod and current_prod not in options:
            options.append(current_prod)
        elif not current_prod and options:
            st.session_state["ops_off_prod"] = options[0]

    def _fmt_prod(prod_id: str) -> str:
        row = product_map.get(prod_id)
        if row is None:
            return prod_id
        name = _str_field(row, "nombre_espanol") or _str_field(row, "nombre_original")
        return f"{prod_id} — {name}" if name else prod_id

    return st.selectbox(
        "Producto",
        tuple(options),
        format_func=_fmt_prod,
        key="ops_off_prod",
    )


def _render_offer_tab(
    client: N8nClient,
    admin_session: str,
    catalogs: _OfferCatalogs,
) -> None:
    if catalogs.offers_error:
        _ = st.warning(f"No se pudieron cargar ofertas: {catalogs.offers_error}")
    today_bogota = datetime.now(tz=BOGOTA_TZ).date()
    offer_map = {
        _str_field(row, "offer_id"): row
        for row in catalogs.offers
        if _str_field(row, "offer_id")
    }
    supplier_map = {
        _str_field(row, "supplier_id"): row
        for row in catalogs.suppliers
        if _str_field(row, "supplier_id")
    }
    product_map = {
        _str_field(row, "product_id"): row
        for row in catalogs.products
        if _str_field(row, "product_id")
    }
    if offer_map:

        def _fmt_offer(offer_id: str) -> str:
            if offer_id == "(Nueva oferta)":
                return "(Nueva oferta)"
            row = offer_map[offer_id]
            prod_id = _str_field(row, "product_id") or "--"
            sup_id = _str_field(row, "supplier_id") or "--"
            state = _str_field(row, "offer_status") or "active"
            return f"{offer_id} — {prod_id} · {sup_id} ({state})"

        selected_existing = st.selectbox(
            "Cargar oferta existente para editar (opcional)",
            ("(Nueva oferta)", *offer_map.keys()),
            format_func=_fmt_offer,
            key="ops_off_existing_select",
        )
        _sync_selected_offer_prefill(offer_map, selected_existing, today_bogota)

    form = _render_offer_form(supplier_map, product_map, today_bogota)
    if not form.submitted:
        return
    try:
        probe = WriteRequest(
            admin_session=admin_session,
            action="upsert_offer",
            target_id=form.offer_id.strip(),
            target_version=1,
            payload=OfferPayload(
                supplier_id=form.supplier_id.strip(),
                product_id=form.product_id.strip(),
                unit_cost=form.unit_cost.strip(),
                source_currency=form.source_currency,
                offer_status=form.offer_status,
                min_qty=form.min_qty,
                max_qty=_parse_optional_int(
                    form.max_qty_raw, field_label="Cantidad máxima"
                ),
                lead_days=_parse_optional_int(
                    form.lead_days_raw, field_label="Días de entrega"
                ),
                warranty_months=_parse_optional_int(
                    form.warranty_raw, field_label="Garantía en meses"
                ),
                availability=_parse_optional_int(
                    form.availability_raw, field_label="Disponibilidad"
                ),
                valid_from=form.valid_from.isoformat(),
                valid_to=form.valid_to.isoformat(),
            ),
        )
    except (ValueError, ValidationError) as err:
        detail = (
            err.errors()[0]["msg"] if isinstance(err, ValidationError) else str(err)
        )
        _ = st.error(f"Datos inválidos: {detail}")
        return
    _build_preview(client, probe)


def _render_cancel_order_section(
    client: N8nClient,
    admin_session: str,
    orders: list[JsonObject],
) -> None:
    with st.container(border=True):
        _ = st.subheader("Cancelar pedido vigente")
        cancellable = _cancellable_orders(orders)
        if not cancellable:
            empty_msg = (
                "No hay pedidos vigentes elegibles para cancelar "
                "(solo se cancelan pedidos antes de envío)."
            )
            _ = st.info(empty_msg)
            return

        order_map = {_str_field(row, "order_id"): row for row in cancellable}

        def _fmt_cancel_order(order_id: str) -> str:
            row = order_map[order_id]
            status_raw = _str_field(row, "status").lower()
            status_lbl = ORDER_STATUS_LABELS.get(status_raw, status_raw)
            total = _str_field(row, "total") or "0"
            currency = _str_field(row, "currency_code") or "COP"
            return f"{order_id} — {status_lbl} ({currency} {total})"

        selected_id = st.selectbox(
            "Seleccionar pedido vigente a cancelar",
            tuple(order_map.keys()),
            format_func=_fmt_cancel_order,
            key="ops_delete_order_select",
        )
        row = order_map[selected_id]
        current_status = _str_field(row, "status").lower()
        status_lbl = ORDER_STATUS_LABELS.get(current_status, current_status)
        curr_code = _str_field(row, "currency_code") or "COP"
        total_val = _str_field(row, "total") or "0"
        delivery_lbl = _str_field(row, "estimated_delivery") or "Sin fecha estimada"
        order_meta = f"Estado: {status_lbl} · Total: {curr_code} {total_val}"
        _ = st.caption(f"{order_meta} · Entrega: {delivery_lbl}")
        cancel_warn = "El pedido pasará a estado terminal 'cancelled' en auditoría."
        _ = st.warning(cancel_warn)
        if st.button(
            "Generar vista previa de cancelación",
            type="primary",
            icon=":material/cancel:",
            key="ops_cancel_order_preview_btn",
        ):
            _submit_order_probe(
                client,
                admin_session,
                order_id=selected_id,
                previous_status=current_status,
                new_status="cancelled",
            )


def _render_deactivate_supplier_section(
    client: N8nClient,
    admin_session: str,
    suppliers: list[JsonObject],
) -> None:
    with st.container(border=True):
        _ = st.subheader("Dar de baja proveedor activo")
        active_list = _active_suppliers(suppliers)
        if not active_list:
            _ = st.info("No hay proveedores activos disponibles para dar de baja.")
            return

        supplier_map = {_str_field(row, "supplier_id"): row for row in active_list}

        def _fmt_active_supplier(supplier_id: str) -> str:
            row = supplier_map[supplier_id]
            name = _str_field(row, "nombre") or supplier_id
            country = _clean_country(_str_field(row, "pais")) or "--"
            currency = _clean_currency(_str_field(row, "currency_code")) or "--"
            return f"{supplier_id} — {name} ({country} · {currency})"

        selected_id = st.selectbox(
            "Seleccionar proveedor activo a dar de baja",
            tuple(supplier_map.keys()),
            format_func=_fmt_active_supplier,
            key="ops_delete_supplier_select",
        )
        row = supplier_map[selected_id]
        name = _sanitize_safe_text(_str_field(row, "nombre"), fallback=selected_id)
        country = _clean_country(_str_field(row, "pais"))
        currency = _clean_currency(_str_field(row, "currency_code"))
        contact = _sanitize_safe_text(_str_field(row, "contacto")) or None
        source = _str_field(row, "source") or "business_sheet"
        sup_meta = f"Nombre: {name} · País: {country or 'N/A'}"
        _ = st.caption(f"{sup_meta} · Moneda: {currency or 'N/A'} · Origen: {source}")
        sup_warn = "El proveedor quedará 'inactive' sin borrar su historial comercial."
        _ = st.warning(sup_warn)
        if st.button(
            "Generar vista previa de baja",
            type="primary",
            icon=":material/person_off:",
            key="ops_deactivate_supplier_preview_btn",
        ):
            try:
                probe = WriteRequest(
                    admin_session=admin_session,
                    action="upsert_supplier",
                    target_id=selected_id,
                    target_version=1,
                    payload=SupplierPayload(
                        nombre=name,
                        status="inactive",
                        pais=country,
                        currency_code=currency,
                        contacto=contact,
                    ),
                )
            except ValidationError as err:
                _ = st.error(f"Datos inválidos: {err.errors()[0]['msg']}")
                return
            _build_preview(client, probe)


def _offer_deactivation_payload(
    row: JsonObject, *, fallback_date: date
) -> OfferPayload:
    return OfferPayload(
        supplier_id=_str_field(row, "supplier_id"),
        product_id=_str_field(row, "product_id"),
        unit_cost=_cost_from_row(row),
        source_currency=_clean_currency(_str_field(row, "source_currency")) or "COP",
        offer_status="inactive",
        min_qty=max(1, _optional_int_from_row(row, "min_qty") or 1),
        max_qty=_optional_int_from_row(row, "max_qty"),
        lead_days=_optional_int_from_row(row, "lead_days"),
        warranty_months=_optional_int_from_row(row, "warranty_months"),
        availability=_optional_int_from_row(row, "availability"),
        valid_from=_date_from_row(row, "valid_from", fallback_date).isoformat(),
        valid_to=_date_from_row(row, "valid_to", fallback_date).isoformat(),
    )


def _render_deactivate_offer_section(
    client: N8nClient,
    admin_session: str,
    offers: list[JsonObject],
) -> None:
    with st.container(border=True):
        _ = st.subheader("Dar de baja oferta activa")
        active_list = _active_offers(offers)
        if not active_list:
            _ = st.info("No hay ofertas activas disponibles para dar de baja.")
            return

        offer_map = {_str_field(row, "offer_id"): row for row in active_list}

        def _fmt_active_offer(offer_id: str) -> str:
            row = offer_map[offer_id]
            prod_id = _str_field(row, "product_id") or "--"
            sup_id = _str_field(row, "supplier_id") or "--"
            currency = _clean_currency(_str_field(row, "source_currency")) or "COP"
            cost = _cost_from_row(row) or "0"
            return f"{offer_id} — {prod_id} · {currency} {cost} ({sup_id})"

        selected_id = st.selectbox(
            "Seleccionar oferta activa a dar de baja",
            tuple(offer_map.keys()),
            format_func=_fmt_active_offer,
            key="ops_delete_offer_select",
        )
        row = offer_map[selected_id]
        prod_id = _str_field(row, "product_id") or "--"
        sup_id = _str_field(row, "supplier_id") or "--"
        curr = _clean_currency(_str_field(row, "source_currency")) or "COP"
        cost = _cost_from_row(row) or "0"
        v_from = _str_field(row, "valid_from")[:ISO_DATE_PREFIX_LEN] or "N/A"
        v_to = _str_field(row, "valid_to")[:ISO_DATE_PREFIX_LEN] or "N/A"
        offer_meta = f"Producto: {prod_id} · Proveedor: {sup_id} · Costo: {curr} {cost}"
        _ = st.caption(f"{offer_meta} · Vigencia: {v_from} a {v_to}")
        _ = st.warning(
            "La oferta quedará 'inactive' sin borrar su historial comercial."
        )
        if st.button(
            "Generar vista previa de baja de oferta",
            type="primary",
            icon=":material/sell:",
            key="ops_deactivate_offer_preview_btn",
        ):
            today_bogota = datetime.now(tz=BOGOTA_TZ).date()
            try:
                probe = WriteRequest(
                    admin_session=admin_session,
                    action="upsert_offer",
                    target_id=selected_id,
                    target_version=1,
                    payload=_offer_deactivation_payload(
                        row, fallback_date=today_bogota
                    ),
                )
            except ValidationError as err:
                _ = st.error(f"Datos inválidos: {err.errors()[0]['msg']}")
                return
            _build_preview(client, probe)


def _render_delete_tab(
    client: N8nClient,
    admin_session: str,
    orders: list[JsonObject],
    suppliers: list[JsonObject],
    offers: list[JsonObject],
) -> None:
    policy_note = (
        "Por trazabilidad comercial (SPEC.md), los pedidos vigentes se cancelan "
        "('cancelled') y los proveedores u ofertas activos se desactivan ('inactive') "
        "conservando su historial auditable."
    )
    _ = st.info(policy_note)
    col_orders, col_suppliers = st.columns(2)
    with col_orders:
        _render_cancel_order_section(client, admin_session, orders)
    with col_suppliers:
        _render_deactivate_supplier_section(client, admin_session, suppliers)
    _render_deactivate_offer_section(client, admin_session, offers)


def _render_pending_preview(
    client: N8nClient,
    store: UserStore,
    current_user: AuthenticatedUser,
) -> None:
    if "pending_write_preview" not in st.session_state:
        return
    pending = _PendingWriteState.model_validate(
        st.session_state["pending_write_preview"]
    )
    req = pending.request
    prev = pending.preview

    with st.container(border=True):
        _ = st.caption("Paso 2 de 2 · Revisión y confirmación aislada")
        _ = st.subheader("Vista previa pendiente de confirmación")
        col1, col2, col3 = st.columns(3)
        with col1:
            _ = st.metric("Acción", _human_action_label(req))
        with col2:
            _ = st.metric(
                "Registro objetivo", str(prev.data.get("targetId", req.target_id))
            )
        with col3:
            _ = st.metric(
                "Versión verificada",
                str(prev.data.get("targetVersion", req.target_version)),
            )
        preview_id = prev.data.get("previewId", "")
        expires_at = prev.data.get("expiresAt", "")
        _ = st.caption(f"Preview: `{preview_id}` · Expira: `{expires_at}`")
        summary_fields = TypeAdapter(
            dict[str, str | int | float | bool]
        ).validate_python(req.payload.model_dump(mode="json", exclude_none=True))
        for field_key, field_val in summary_fields.items():
            _ = st.markdown(f"- **{field_key}:** `{field_val}`")
        with st.expander("JSON de vista previa"):
            _ = st.json(prev.model_dump(mode="json", by_alias=True))

        if st.button(
            "Volver y descartar vista previa",
            icon=":material/arrow_back:",
            key="ops_discard_preview",
        ):
            _clear_session_keys(
                "pending_write_preview", "ops_confirm_checkbox", "ops_admin_pwd"
            )
            st.rerun()

        with st.form("ops_commit_form", border=False):
            confirmed = st.checkbox(
                "Confirmo que revisé la vista previa y autorizo esta escritura",
                value=False,
                key="ops_confirm_checkbox",
            )
            admin_password = st.text_input(
                "Tu contraseña de Administrador actual",
                type="password",
                autocomplete="off",
                key="ops_admin_pwd",
            )
            confirm_submitted = st.form_submit_button(
                "Confirmar y ejecutar escritura",
                type="primary",
                icon=":material/check_circle:",
            )

    if not confirm_submitted:
        return
    if not confirmed:
        _ = st.warning(
            "Debes marcar la casilla de confirmación antes de ejecutar la escritura."
        )
        return
    if not store.verify_admin_password(current_user.username, admin_password):
        _ = st.error("Verificación fallida: contraseña de Administrador incorrecta.")
        return

    try:
        result = client.commit(req, prev, confirmed=True)
    except N8nClientError as error:
        if error.code == "WRITE_UNCERTAIN":
            uncertain_msg = (
                "Resultado incierto: verifica Google Sheets antes de reintentar."
            )
            _ = st.warning(uncertain_msg)
            return
        read_failure(error)
        return

    op_id = result.data.get("operationId", result.request_id)
    _clear_session_keys(
        "pending_write_preview", "ops_confirm_checkbox", "ops_admin_pwd"
    )
    st.session_state["ops_feedback"] = (
        f"{result.output} (Operación: {op_id}, solicitud: {result.request_id})."
    )
    st.rerun()


def render_operations(
    client: N8nClient,
    store: UserStore,
    current_user: AuthenticatedUser,
    session_id: str,
) -> None:
    """Render confirmed administrative write forms exclusively for Admins."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _ = st.title("Operaciones confirmadas")
        if not can_manage_orders(current_user.role):
            _ = st.error(
                "Las operaciones de escritura son exclusivas para el rol Administrador."
            )
            return

        subtitle = (
            "Genera una vista previa validada por versión y confirma antes de escribir."
        )
        _ = st.markdown(subtitle)
        _flash_feedback()
        if "pending_write_preview" in st.session_state:
            _render_pending_preview(client, store, current_user)
            return

        admin_session = _normalized_admin_session(session_id)
        orders, orders_error = _load_resource_items(client, admin_session, "orders")
        suppliers, suppliers_error = _load_resource_items(
            client, admin_session, "suppliers"
        )
        offers, offers_error = _load_resource_items(client, admin_session, "offers")
        products, _ = _load_resource_items(client, admin_session, "products")

        tab_order, tab_supplier, tab_offer, tab_delete = st.tabs(
            [
                ":material/local_shipping: Estado de pedido",
                ":material/store: Proveedor",
                ":material/sell: Oferta",
                ":material/delete_sweep: Eliminar / Dar de baja",
            ]
        )
        with tab_order:
            _render_order_status_tab(client, admin_session, orders, orders_error)
        with tab_supplier:
            _render_supplier_tab(client, admin_session, suppliers, suppliers_error)
        with tab_offer:
            _render_offer_tab(
                client,
                admin_session,
                _OfferCatalogs(
                    offers=offers,
                    suppliers=suppliers,
                    products=products,
                    offers_error=offers_error,
                ),
            )
        with tab_delete:
            _render_delete_tab(client, admin_session, orders, suppliers, offers)
