"""Admin-only confirmed write operations with preview and step-up verification."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, ClassVar, Final, Literal
from zoneinfo import ZoneInfo

import streamlit as st
from app.components.states import read_failure
from app.services.admin_write import (
    OfferPayload,
    OrderStatusPayload,
    SupplierPayload,
    WriteRequest,
    WriteResponse,
)
from app.services.client_errors import N8nClientError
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
SUPPLIER_STATUSES: Final[tuple[Literal["active", "inactive"], ...]] = (
    "active",
    "inactive",
)
CURRENCIES: Final[tuple[Literal["COP", "USD"], ...]] = ("COP", "USD")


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


def _render_order_status_tab(client: N8nClient, admin_session: str) -> None:
    previous_status = st.selectbox(
        "Estado actual del pedido",
        tuple(ORDER_TRANSITIONS.keys()),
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
            key="ops_order_new_status",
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


def _render_supplier_tab(client: N8nClient, admin_session: str) -> None:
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
    selected_currency: Literal["COP", "USD"] | None = (
        currency_choice if currency_choice in ("COP", "USD") else None
    )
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
            _ = st.metric("Acción", str(prev.data.get("action", req.action)))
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
        tab_order, tab_supplier, tab_offer = st.tabs(
            [
                ":material/local_shipping: Estado de pedido",
                ":material/store: Proveedor",
                ":material/sell: Oferta",
            ]
        )
        with tab_order:
            _render_order_status_tab(client, admin_session)
        with tab_supplier:
            _render_supplier_tab(client, admin_session)
        with tab_offer:
            _render_offer_tab(client, admin_session)
