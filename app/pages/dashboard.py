"""Read-only dashboard for sourced commercial values and catalog totals."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import streamlit as st
from app.components.formatting import (
    format_currency_amount,
    friendly_source,
    friendly_status,
)
from app.components.states import read_failure, read_state
from app.services.admin_contracts import ReadRequest, ReadResource
from app.services.client_errors import N8nClientError
from app.services.dashboard_metrics import Metrics, Period, calculate_metrics
from app.services.read_pages import read_all
from app.services.users import UserRole, can_view_financials

if TYPE_CHECKING:
    from app.services.admin_contracts import ReadEvidence
    from app.services.n8n_client import N8nClient


def period_input(key: str) -> Period | None:
    """Collect an inclusive period without treating incomplete input as data."""
    today = datetime.now(ZoneInfo("America/Bogota")).date()
    with st.form(key, border=True):
        col_start, col_end, col_action = st.columns(
            [2, 2, 1], vertical_alignment="bottom"
        )
        with col_start:
            start = st.date_input(
                "Desde",
                value=today - timedelta(days=30),
                key=f"{key}_start",
                help="Fecha inicial inclusive (zona horaria America/Bogota).",
            )
        with col_end:
            end = st.date_input(
                "Hasta",
                value=today,
                key=f"{key}_end",
                help="Fecha final inclusive del periodo consultado.",
            )
        with col_action:
            _ = st.form_submit_button(
                "Aplicar periodo",
                type="primary",
                icon=":material/date_range:",
                width="stretch",
            )
    if start > end:
        _ = st.warning(
            "Selecciona un periodo válido con inicio anterior o igual al fin."
        )
        return None
    return Period(start, end)


def load_metrics(client: N8nClient, session_id: str, period: Period) -> Metrics | None:
    """Read both complete resources and display their retrieval evidence."""
    placeholder = st.empty()
    with placeholder.container():
        read_state("loading")
    try:
        quotes = read_all(
            client,
            ReadRequest(sessionId=session_id, resource="quotes", page=1, pageSize=100),
        )
        orders = read_all(
            client,
            ReadRequest(sessionId=session_id, resource="orders", page=1, pageSize=100),
        )
    except N8nClientError as error:
        _ = placeholder.empty()
        read_failure(error)
        return None
    _ = placeholder.empty()
    with st.expander("Trazabilidad y fuentes consultadas", icon=":material/verified:"):
        _show_evidence(quotes.evidence, "Cotizaciones")
        _show_evidence(orders.evidence, "Pedidos")
    metrics = calculate_metrics(quotes.items, orders.items, period)
    if metrics.invalid_dates or metrics.invalid_amounts or metrics.invalid_statuses:
        counts = f"{metrics.invalid_dates} fechas, {metrics.invalid_amounts} importes"
        _ = st.warning(
            f"Datos excluidos: {counts}, {metrics.invalid_statuses} estados."
        )
    if metrics.missing_profit:
        _ = st.caption(
            f"Utilidad estimada no informada en {metrics.missing_profit} cotizaciones."
        )
    return metrics


def _show_evidence(evidence: tuple[ReadEvidence, ...], label: str) -> None:
    if not evidence:
        _ = st.caption(f"{label}: fuente y hora de consulta no informadas.")
    for item in dict.fromkeys((e.source, e.sheet, e.retrieved_at) for e in evidence):
        _ = st.caption(f"{label}: fuente {item[0]} / {item[1]}; consulta {item[2]}.")


def _load_catalog_totals(
    client: N8nClient, session_id: str, role: UserRole
) -> list[tuple[str, int, str]]:
    queries: list[tuple[ReadResource, str, str]] = [
        ("products", "Productos en catálogo", ":material/pedal_bike:"),
        ("inventory", "Registros de inventario", ":material/inventory_2:"),
    ]
    if role != "viewer":
        queries.append(("offers", "Ofertas activas", ":material/local_offer:"))
    if role == "admin":
        queries.append(("suppliers", "Proveedores", ":material/store:"))
    else:
        queries.append(("policies", "Políticas vigentes", ":material/policy:"))

    totals: list[tuple[str, int, str]] = []
    for res, label, icon in queries:
        try:
            resp = client.read(
                ReadRequest(sessionId=session_id, resource=res, page=1, pageSize=1)
            )
        except N8nClientError:
            return []
        if resp.status == "ok":
            totals.append((label, resp.data.total, icon))
    return totals


def render_dashboard(
    client: N8nClient, session_id: str, role: UserRole = "admin"
) -> None:
    """Render catalog overview plus quoted, active, and delivered commercial amounts."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _render_dashboard_content(client, session_id, role)


def _render_metric_card(
    metric: str, title: str, definition: str, metrics: Metrics
) -> None:
    with st.container(border=True):
        _ = st.subheader(title)
        _ = st.caption(definition)
        totals: dict[tuple[str, str, str], Decimal] = defaultdict(Decimal)
        for point in metrics.points:
            if point.metric == metric:
                totals[point.currency, point.source, point.status] += point.amount
        if not totals:
            _ = st.info(
                "Sin valores disponibles; cambia el periodo o revisa los datos."
            )
            return
        for (currency, source, status), amount in sorted(totals.items()):
            source_label, badge_color = friendly_source(source)
            _ = st.metric(
                label=f"Estado: {friendly_status(status)} ({currency})",
                value=format_currency_amount(currency, amount),
                border=True,
            )
            _ = st.badge(source_label, icon=":material/label:", color=badge_color)


def _render_dashboard_content(
    client: N8nClient, session_id: str, role: UserRole
) -> None:
    _ = st.title("Dashboard")
    _ = st.markdown(
        "Resumen operativo del catálogo y actividad comercial sin mezclar monedas."
    )
    catalog_totals = _load_catalog_totals(client, session_id, role)
    if catalog_totals:
        _ = st.subheader("Resumen del catálogo y operación")
        cols = st.columns(len(catalog_totals), gap="medium")
        for col, (label, total, icon) in zip(cols, catalog_totals, strict=True):
            with col:
                _ = st.metric(
                    label=label,
                    value=f"{total:,}",
                    icon=icon,
                    border=True,
                )

    _ = st.subheader("Actividad comercial por periodo")
    period = period_input("dashboard_period")
    if period is None:
        return
    metrics = load_metrics(client, session_id, period)
    if metrics is None:
        return
    _ = st.caption(f"Periodo: {period.start} a {period.end}. Fechas de pedidos en UTC.")

    if not metrics.points and not metrics.statuses and not metrics.quote_statuses:
        msg = (
            "Todavía no hay cotizaciones ni pedidos en Google Sheets para este periodo."
        )
        _ = st.info(
            f"{msg} Consulta el catálogo y ofertas en Registros o Estadísticas."
        )
        return

    definitions: list[tuple[str, str, str]] = [
        (
            "quoted",
            ":material/request_quote: Cotizaciones",
            "Suma de sale_total por fecha comercial, antes de impuestos.",
        ),
        (
            "active",
            ":material/local_shipping: Pedidos activos",
            "Suma de total por creación UTC; excluye cancelados y entregados.",
        ),
        (
            "delivered",
            ":material/check_circle: Pedidos entregados",
            "Suma de total por creación UTC con estado entregado.",
        ),
    ]
    if can_view_financials(role):
        definitions.append(
            (
                "profit",
                ":material/trending_up: Utilidad estimada",
                "Suma de utilidad informada; no equivale a utilidad neta contable.",
            )
        )

    for row_start in range(0, len(definitions), 2):
        row_items = definitions[row_start : row_start + 2]
        cols = st.columns(len(row_items), gap="medium")
        for col, (metric, title, definition) in zip(cols, row_items, strict=True):
            with col:
                _render_metric_card(metric, title, definition, metrics)
