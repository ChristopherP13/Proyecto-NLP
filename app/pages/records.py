"""Read-only administrative resource browser with clean tables and detail cards."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, Literal, Protocol

import streamlit as st
from app.components.formatting import friendly_source, friendly_status
from app.components.record_views import (
    build_summary_table,
    extract_detail_sections,
    record_title_and_subtitle,
)
from app.components.states import read_failure, read_state
from app.services.admin_contracts import ReadRequest, ReadResource
from app.services.client_errors import N8nClientError
from app.services.reports import customer_quote_pdf, profitability_pdf
from app.services.users import UserRole, allowed_resources, can_view_financials
from pydantic import TypeAdapter, ValidationError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from app.services.admin_contracts import JsonObject, ReadData
    from app.services.n8n_client import N8nClient
    from streamlit.delta_generator import DeltaGenerator


class _DataframeWidget(Protocol):
    def dataframe(
        self,
        data: list[dict[str, str]],
        *,
        hide_index: bool | None = None,
        width: Literal["stretch", "content"] = "stretch",
        alt: str | None = None,
    ) -> DeltaGenerator: ...


_df_widget: _DataframeWidget = st
PAGE_SIZE: Final = 10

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


def _escape_md(text: str) -> str:
    escaped = text
    for char in ("\\", "`", "*", "_", "[", "]", "<", ">"):
        escaped = escaped.replace(char, f"\\{char}")
    return escaped


def render_records(
    client: N8nClient, session_id: str, role: UserRole = "admin"
) -> None:
    """Render one filtered page of records permitted for the active role."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _render_records_content(client, session_id, role)


def _render_fields_grid(pairs: Sequence[tuple[str, str]]) -> None:
    col_left, col_right = st.columns(2, gap="small")
    for idx, (label, value) in enumerate(pairs):
        target = col_left if idx % 2 == 0 else col_right
        with target:
            _ = st.caption(label)
            _ = st.markdown(_escape_md(value))


def _load_quote_lines(
    client: N8nClient,
    session_id: str,
    quote_id: str,
) -> list[JsonObject]:
    if not quote_id:
        return []
    try:
        response = client.read(
            ReadRequest(
                sessionId=session_id,
                resource="quote_details",
                page=1,
                pageSize=50,
                search=quote_id,
            )
        )
    except N8nClientError:
        return []
    if response.status != "ok" or response.data.resource != "quote_details":
        return []
    return [
        item
        for item in response.data.items
        if str(item.get("quote_id") or "").strip() == quote_id
    ]


def _render_quote_pdf_actions(
    client: N8nClient,
    session_id: str,
    row: JsonObject,
    role: UserRole,
) -> None:
    quote_id = str(row.get("quote_id") or "").strip()
    if not quote_id:
        return
    matching_lines = _load_quote_lines(client, session_id, quote_id)
    _ = st.divider()
    _ = st.caption("Documentos PDF de la cotización")
    _ = st.download_button(
        "Descargar cotización pública (PDF)",
        data=customer_quote_pdf(row, matching_lines),
        file_name=f"cotizacion-{quote_id}.pdf",
        mime="application/pdf",
        icon=":material/picture_as_pdf:",
        key=f"dl_public_quote_{quote_id}",
        width="stretch",
    )
    if can_view_financials(role):
        _ = st.download_button(
            "Descargar informe interno de rentabilidad (PDF)",
            data=profitability_pdf(row, matching_lines),
            file_name=f"rentabilidad-{quote_id}.pdf",
            mime="application/pdf",
            icon=":material/analytics:",
            key=f"dl_internal_quote_{quote_id}",
            width="stretch",
        )


def _render_status_badges(row: JsonObject) -> None:
    status_raw = str(row.get("status") or row.get("offer_status") or "").strip()
    source_raw = str(row.get("source") or "").strip()
    if not status_raw and not source_raw:
        return
    with st.container(horizontal=True):
        if status_raw:
            _ = st.badge(
                friendly_status(status_raw),
                icon=":material/check_circle:",
                color="blue",
            )
        if source_raw:
            src_label, src_color = friendly_source(source_raw)
            _ = st.badge(src_label, icon=":material/label:", color=src_color)


def _render_record_detail(
    client: N8nClient,
    session_id: str,
    resource: ReadResource,
    items: Sequence[JsonObject],
    role: UserRole,
) -> None:
    option_labels: list[str] = []
    for idx, row in enumerate(items, start=1):
        title, subtitle = record_title_and_subtitle(resource, row)
        suffix = f" ({subtitle})" if subtitle else ""
        option_labels.append(f"{idx}. {title}{suffix}")

    selected = st.selectbox(
        "Seleccionar registro",
        range(len(option_labels)),
        format_func=option_labels.__getitem__,
    )
    row = items[selected]
    title, subtitle = record_title_and_subtitle(resource, row)
    _ = st.subheader(title)
    if subtitle:
        _ = st.caption(subtitle)

    _render_status_badges(row)

    main_fields, parsed_sections, technical_fields = extract_detail_sections(row, role)
    if main_fields:
        _render_fields_grid(main_fields)

    for section_title, sub_pairs in parsed_sections:
        _ = st.markdown(f"#### {_escape_md(section_title)}")
        _render_fields_grid(sub_pairs)

    if role == "admin" and technical_fields:
        with st.expander("Datos técnicos", icon=":material/code:"):
            for tech_label, tech_val in technical_fields:
                _ = st.text(f"{tech_label}: {tech_val}")

    if resource == "quotes":
        _render_quote_pdf_actions(client, session_id, row, role)


def _render_pagination_bar(
    current_page: int, total_pages: int, *, key_prefix: str
) -> None:
    cols = st.columns([1, 1, 3, 1, 1], vertical_alignment="center")
    at_start = current_page <= 1
    at_end = current_page >= total_pages
    with cols[0]:
        go_first = st.button(
            "",
            icon=":material/first_page:",
            help="Primera página",
            key=f"rec_first_{key_prefix}",
            disabled=at_start,
            width="stretch",
        )
    with cols[1]:
        go_prev = st.button(
            "",
            icon=":material/chevron_left:",
            help="Página anterior",
            key=f"rec_prev_{key_prefix}",
            disabled=at_start,
            width="stretch",
        )
    with cols[2], st.container(horizontal_alignment="center"):
        _ = st.caption(f"Página {current_page} de {total_pages}")
    with cols[3]:
        go_next = st.button(
            "",
            icon=":material/chevron_right:",
            help="Página siguiente",
            key=f"rec_next_{key_prefix}",
            disabled=at_end,
            width="stretch",
        )
    with cols[4]:
        go_last = st.button(
            "",
            icon=":material/last_page:",
            help="Última página",
            key=f"rec_last_{key_prefix}",
            disabled=at_end,
            width="stretch",
        )

    target: int | None = None
    if go_first:
        target = 1
    elif go_prev:
        target = max(1, current_page - 1)
    elif go_next:
        target = min(total_pages, current_page + 1)
    elif go_last:
        target = total_pages
    if target is not None and target != current_page:
        st.session_state["records_page"] = target
        st.rerun()


def _render_records_table(
    client: N8nClient,
    session_id: str,
    resource: ReadResource,
    data: ReadData,
    role: UserRole,
) -> None:
    total_pages = max(1, (data.total + PAGE_SIZE - 1) // PAGE_SIZE)
    current_page = data.page if data.page is not None else 1
    col_list, col_detail = st.columns([1.25, 1], gap="large")
    with col_list, st.container(border=True):
        _ = st.subheader("Registros de esta página")
        _render_pagination_bar(current_page, total_pages, key_prefix="top")
        table_rows = build_summary_table(resource, data.items, role)
        _ = _df_widget.dataframe(
            table_rows,
            hide_index=True,
            width="stretch",
            alt=f"Listado tabular de {resource}",
        )
        _render_pagination_bar(current_page, total_pages, key_prefix="bottom")
    with col_detail, st.container(border=True):
        _ = st.subheader("Detalle del registro")
        _render_record_detail(client, session_id, resource, data.items, role)


def _current_page_for_filters(
    filter_signature: tuple[ReadResource, str | None, str | None],
) -> int:
    if (
        "records_filter_sig" not in st.session_state
        or st.session_state["records_filter_sig"] != filter_signature
    ):
        st.session_state["records_filter_sig"] = filter_signature
        st.session_state["records_page"] = 1
    if "records_page" not in st.session_state:
        return 1
    try:
        parsed = TypeAdapter(int).validate_python(st.session_state["records_page"])
    except ValidationError:
        return 1
    return max(1, parsed)


def _render_records_content(client: N8nClient, session_id: str, role: UserRole) -> None:
    _ = st.title("Registros")
    _ = st.markdown(
        "Explora las tablas en Google Sheets por recurso, búsqueda y estado."
    )
    permitted = set(allowed_resources(role))
    resource_labels = tuple(
        label for label, resource in RESOURCES.items() if resource in permitted
    )
    with st.form("record_filters", border=True):
        col_res, col_search, col_status = st.columns(
            [2, 3, 2], vertical_alignment="bottom"
        )
        with col_res:
            resource_label = st.selectbox("Recurso", resource_labels)
        with col_search:
            search = st.text_input(
                "Buscar",
                max_chars=200,
                placeholder="Nombre, SKU, ID...",
            )
        with col_status:
            status = st.text_input(
                "Estado",
                max_chars=200,
                placeholder="Ej. active, historical",
            )
        _ = st.form_submit_button(
            "Consultar registros",
            type="primary",
            icon=":material/search:",
        )

    selected_resource = RESOURCES[resource_label]
    clean_search = search.strip() or None
    clean_status = status.strip() or None
    current_page = _current_page_for_filters(
        (selected_resource, clean_search, clean_status)
    )
    request = ReadRequest(
        sessionId=session_id,
        resource=selected_resource,
        page=current_page,
        pageSize=PAGE_SIZE,
        search=clean_search,
        status=clean_status,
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
    total_pages = max(1, (data.total + PAGE_SIZE - 1) // PAGE_SIZE)
    page_info = f"Recurso: {resource_label} · Página {data.page} de {total_pages}"
    _ = st.caption(f"{page_info} · Total: {data.total}")
    if response.evidence:
        with st.expander(
            "Fuente y trazabilidad de la consulta", icon=":material/verified:"
        ):
            for evidence in response.evidence:
                _ = st.caption(f"Fuente: {evidence.source} / {evidence.sheet}")
                _ = st.caption(f"Consultado: {evidence.retrieved_at}")
    if not data.items:
        read_state("empty")
        return

    _render_records_table(
        client,
        session_id,
        selected_resource,
        data,
        role,
    )
