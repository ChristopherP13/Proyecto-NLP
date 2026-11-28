"""Read-only administrative resource browser."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

import streamlit as st
from app.components.states import read_failure, read_state
from app.services.admin_contracts import ReadRequest, ReadResource
from app.services.client_errors import N8nClientError

if TYPE_CHECKING:
    from app.services.n8n_client import N8nClient

RESOURCES: Final[dict[str, ReadResource]] = {
    "Productos": "products",
    "Proveedores": "suppliers",
    "Ofertas": "offers",
    "Inventario": "inventory",
    "Cotizaciones": "quotes",
    "Detalles de cotización": "quote_details",
    "Pedidos": "orders",
    "Detalles de pedido": "order_details",
    "Historial de pedidos": "order_history",
    "Políticas": "policies",
    "Auditoría": "audit",
}


def render_records(client: N8nClient, session_id: str) -> None:
    """Render one filtered page of records from the authenticated read API."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _render_records_content(client, session_id)


def _render_records_content(client: N8nClient, session_id: str) -> None:
    _ = st.title("Registros")
    with st.form("record_filters"):
        resource = st.selectbox("Recurso", tuple(RESOURCES))
        search = st.text_input("Buscar", max_chars=200)
        status = st.text_input("Estado", max_chars=200)
        page = st.number_input("Página", min_value=1, max_value=100_000, value=1)
        _ = st.form_submit_button("Consultar registros", type="primary")

    request = ReadRequest(
        sessionId=session_id,
        resource=RESOURCES[resource],
        page=int(page),
        pageSize=10,
        search=search.strip() or None,
        status=status.strip() or None,
    )
    placeholder = st.empty()
    with placeholder.container():
        read_state("loading")
    try:
        response = client.read(request)
    except N8nClientError as error:
        _ = placeholder.empty()
        read_failure(error)
        return
    _ = placeholder.empty()
    data = response.data
    if (
        response.status != "ok"
        or data.resource != request.resource
        or data.page != request.page
        or data.page_size != request.page_size
    ):
        read_state("error")
        return
    _ = st.caption(f"Página {data.page} · Total: {data.total}")
    for evidence in response.evidence:
        _ = st.caption(f"Fuente: {evidence.source} / {evidence.sheet}")
        _ = st.caption(f"Consultado: {evidence.retrieved_at}")
    if not data.items:
        read_state("empty")
        return
    _ = st.subheader("Registros de esta página")
    labels: list[str] = []
    for index, row in enumerate(data.items, start=1):
        fields = (
            "product_id",
            "supplier_id",
            "offer_id",
            "quote_id",
            "order_id",
            "nombre_espanol",
            "nombre_original",
            "nombre",
            "sku",
            "status",
        )
        values = [
            f"{key}: {row[key]}" for key in fields if row.get(key) not in (None, "")
        ]
        label = f"{index}. " + (" | ".join(values) if values else "Sin identificador")
        labels.append(label)
        _ = st.text(label)
    selected = st.selectbox(
        "Seleccionar registro", range(len(labels)), format_func=labels.__getitem__
    )
    _ = st.subheader("Detalle del registro")
    for key, value in data.items[selected].items():
        _ = st.text(f"{key}: {value}")
