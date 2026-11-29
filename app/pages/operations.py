"""Admin-only confirmed write operations with preview and step-up verification."""

from __future__ import annotations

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

from datetime import datetime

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


class _PendingWriteState(BaseModel):
    """Typed container storing a pending request alongside its server preview."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    request: WriteRequest
    preview: WriteResponse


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


def _load_resource_items(
    client: N8nClient,
    admin_session: str,
    resource: Literal["orders", "suppliers"],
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


def _format_order_status(status_key: str) -> str:
    return ORDER_STATUS_LABELS.get(status_key, status_key)


def _human_action_label(request: WriteRequest) -> str:
    if (
        isinstance(request.payload, OrderStatusPayload)
        and request.payload.new_status == "cancelled"
    ):
        return "Cancelar pedido (baja lógica)"
    if (
        isinstance(request.payload, SupplierPayload)
        and request.payload.status == "inactive"
    ):
        return "Dar de baja proveedor (desactivar)"
    labels: dict[str, str] = {
        "update_order_status": "Actualizar estado de pedido",
        "upsert_supplier": "Crear o actualizar proveedor",
        "upsert_offer": "Crear o actualizar oferta",
    }
    return labels.get(request.action, request.action)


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
    if updatable:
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
                "Generar vista previa",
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
        return

    _ = st.info("No hay pedidos vigentes registrados en Google Sheets todavía.")
    with st.expander("Ingresar pedido manualmente", expanded=True):
        previous_status = st.selectbox(
            "Estado actual del pedido",
            tuple(ORDER_TRANSITIONS.keys()),
            format_func=_format_order_status,
            key="ops_order_prev_status",
        )
        allowed_targets = ORDER_TRANSITIONS[previous_status]
        with st.form("ops_order_status_form", border=True):
            _ = st.subheader("Actualizar estado de pedido")
            order_id = st.text_input(
                "ID de pedido",
                placeholder="Ej. ORD-001",
                key="ops_order_id",
            )
            new_status = st.selectbox(
                "Nuevo estado",
                allowed_targets,
                format_func=_format_order_status,
                key="ops_order_new_status",
            )
            submitted = st.form_submit_button(
                "Generar vista previa",
                type="primary",
                icon=":material/preview:",
            )
        if submitted:
            _submit_order_probe(
                client,
                admin_session,
                order_id=order_id,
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
            "Generar vista previa",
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


def _render_offer_tab(client: N8nClient, admin_session: str) -> None:
    today_bogota = datetime.now(tz=BOGOTA_TZ).date()
    with st.form("ops_offer_form", border=True):
        _ = st.subheader("Crear o actualizar oferta de proveedor")
        col1, col2, col3 = st.columns(3)
        with col1:
            offer_id = st.text_input(
                "ID de oferta", placeholder="Ej. OFF-001", key="ops_off_id"
            )
            supplier_id = st.text_input(
                "ID de proveedor", placeholder="Ej. SUP-001", key="ops_off_sup"
            )
            product_id = st.text_input(
                "ID de producto", placeholder="Ej. AW-749", key="ops_off_prod"
            )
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
            "Generar vista previa",
            type="primary",
            icon=":material/preview:",
        )
    if not submitted:
        return
    try:
        probe = WriteRequest(
            admin_session=admin_session,
            action="upsert_offer",
            target_id=offer_id.strip(),
            target_version=1,
            payload=OfferPayload(
                supplier_id=supplier_id.strip(),
                product_id=product_id.strip(),
                unit_cost=unit_cost.strip(),
                source_currency=source_currency,
                offer_status=offer_status,
                min_qty=min_qty,
                max_qty=_parse_optional_int(max_qty_raw, field_label="Cantidad máxima"),
                lead_days=_parse_optional_int(
                    lead_days_raw, field_label="Días de entrega"
                ),
                warranty_months=_parse_optional_int(
                    warranty_raw, field_label="Garantía en meses"
                ),
                availability=_parse_optional_int(
                    availability_raw, field_label="Disponibilidad"
                ),
                valid_from=valid_from.isoformat(),
                valid_to=valid_to.isoformat(),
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


def _render_delete_tab(
    client: N8nClient,
    admin_session: str,
    orders: list[JsonObject],
    suppliers: list[JsonObject],
) -> None:
    policy_note = (
        "Por trazabilidad comercial (SPEC.md), los pedidos vigentes se cancelan "
        "('cancelled') y los proveedores activos se desactivan ('inactive') "
        "conservando su historial auditable."
    )
    _ = st.info(policy_note)
    col_orders, col_suppliers = st.columns(2)
    with col_orders:
        _render_cancel_order_section(client, admin_session, orders)
    with col_suppliers:
        _render_deactivate_supplier_section(client, admin_session, suppliers)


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
        with st.expander("JSON de vista previa"):
            _ = st.json(prev.model_dump(mode="json", by_alias=True))

        if st.button(
            "Descartar vista previa",
            icon=":material/close:",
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
                "Resultado incierto: reconcilia el estado antes de reintentar."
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
        _render_pending_preview(client, store, current_user)

        admin_session = _normalized_admin_session(session_id)
        orders, orders_error = _load_resource_items(client, admin_session, "orders")
        suppliers, suppliers_error = _load_resource_items(
            client, admin_session, "suppliers"
        )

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
            _render_offer_tab(client, admin_session)
        with tab_delete:
            _render_delete_tab(client, admin_session, orders, suppliers)
