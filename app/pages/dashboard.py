"""Read-only dashboard for sourced commercial values."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import TYPE_CHECKING
from zoneinfo import ZoneInfo

import streamlit as st
from app.components.states import read_failure, read_state
from app.services.admin_contracts import ReadRequest
from app.services.client_errors import N8nClientError
from app.services.dashboard_metrics import Metrics, Period, calculate_metrics
from app.services.read_pages import read_all

if TYPE_CHECKING:
    from app.services.admin_contracts import ReadEvidence
    from app.services.n8n_client import N8nClient


def period_input(key: str) -> Period | None:
    """Collect an inclusive period without treating incomplete input as data."""
    today = datetime.now(ZoneInfo("America/Bogota")).date()
    with st.form(key):
        start = st.date_input(
            "Desde", value=today - timedelta(days=30), key=f"{key}_start"
        )
        end = st.date_input("Hasta", value=today, key=f"{key}_end")
        _ = st.form_submit_button("Aplicar periodo", type="primary")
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


def render_dashboard(client: N8nClient, session_id: str) -> None:
    """Render quoted, active and delivered amounts without converting currency."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _render_dashboard_content(client, session_id)


def _render_dashboard_content(client: N8nClient, session_id: str) -> None:
    _ = st.title("Dashboard")
    period = period_input("dashboard_period")
    if period is None:
        return
    metrics = load_metrics(client, session_id, period)
    if metrics is None:
        return
    _ = st.caption(f"Periodo: {period.start} a {period.end}. Fechas de pedidos en UTC.")
    definitions = (
        (
            "quoted",
            "Cotizaciones",
            "Suma de sale_total por business_date, antes de impuestos.",
        ),
        (
            "active",
            "Pedidos activos",
            "Suma de total por created_at; excluye cancelados y entregados.",
        ),
        (
            "delivered",
            "Pedidos entregados",
            "Suma de total por created_at con estado delivered.",
        ),
        (
            "profit",
            "Utilidad estimada",
            "Suma de estimated_profit informado; no es utilidad neta contable.",
        ),
    )
    for metric, title, definition in definitions:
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
        for (currency, source, status), amount in sorted(totals.items()):
            _ = st.write(f"{currency}: {amount} | Fuente: {source} | Estado: {status}")
