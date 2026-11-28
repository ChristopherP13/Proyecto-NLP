"""Read-only period statistics with tabular values and units."""

from __future__ import annotations

from math import isfinite
from typing import TYPE_CHECKING, Protocol

import streamlit as st
from app.pages.dashboard import load_metrics, period_input

if TYPE_CHECKING:
    from datetime import date

    from app.services.n8n_client import N8nClient
    from streamlit.delta_generator import DeltaGenerator


class _DataElements(Protocol):
    def table(self, data: list[dict[str, str | int]]) -> DeltaGenerator: ...

    def line_chart(
        self,
        data: dict[str, list[date] | list[float]],
        *,
        x: str,
        y: str,
        y_label: str,
    ) -> DeltaGenerator: ...


elements: _DataElements = st


def render_statistics(client: N8nClient, session_id: str) -> None:
    """Show daily observed amounts and order status counts with provenance."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _render_statistics_content(client, session_id)


def _render_statistics_content(client: N8nClient, session_id: str) -> None:
    _ = st.title("Estadísticas")
    period = period_input("statistics_period")
    if period is None:
        return
    metrics = load_metrics(client, session_id, period)
    if metrics is None:
        return
    _ = st.caption(f"Periodo: {period.start} a {period.end}. Importes sin conversión.")
    _ = st.caption("Cotizaciones por fecha comercial; pedidos por creación UTC.")
    _ = st.subheader("Valores diarios")
    _ = st.caption("Cotizaciones: sale_total antes de impuestos; utilidad informada.")
    _ = st.caption("Pedidos activos excluyen cancelados y entregados.")
    names = {
        "quoted": "Cotizaciones",
        "profit": "Utilidad estimada",
        "active": "Pedidos activos",
        "delivered": "Pedidos entregados",
    }
    if metrics.points:
        groups = sorted(
            {(p.metric, p.currency, p.source, p.status) for p in metrics.points}
        )
        group = st.selectbox(
            "Serie para el gráfico",
            groups,
        )
        points = [
            p
            for p in metrics.points
            if (p.metric, p.currency, p.source, p.status) == group
        ]
        _ = st.caption("Gráfico aproximado; la tabla conserva valores exactos.")
        chart_points = [(p.day, float(p.amount)) for p in points]
        if all(isfinite(amount) for _, amount in chart_points):
            _ = elements.line_chart(
                {
                    "Fecha": [day for day, _ in chart_points],
                    "Importe": [amount for _, amount in chart_points],
                },
                x="Fecha",
                y="Importe",
                y_label=group[1],
            )
        else:
            _ = st.warning("El importe excede el rango del gráfico; consulta la tabla.")
        _ = elements.table(
            [
                {
                    "Fecha": p.day.isoformat(),
                    "Indicador": names[p.metric],
                    "Moneda": p.currency,
                    "Importe": str(p.amount),
                    "Fuente": p.source,
                    "Estado": p.status,
                }
                for p in metrics.points
            ]
        )
    else:
        _ = st.info("Sin valores disponibles; cambia el periodo o revisa los datos.")
    _ = st.subheader("Pedidos por estado")
    _ = st.caption("Número de pedidos por estado actual y fecha de creación.")
    if metrics.statuses:
        _ = elements.table(
            [
                {"Estado": status, "Fuente": source, "Pedidos": count}
                for status, source, count in metrics.statuses
            ]
        )
    else:
        _ = st.info("Sin estados disponibles; cambia el periodo o revisa los datos.")
    _ = st.subheader("Cotizaciones por estado")
    _ = st.caption("Número de cotizaciones por estado actual y fecha comercial.")
    if metrics.quote_statuses:
        _ = elements.table(
            [
                {"Estado": status, "Fuente": source, "Cotizaciones": count}
                for status, source, count in metrics.quote_statuses
            ]
        )
    else:
        _ = st.info("Sin estados disponibles; cambia el periodo o revisa los datos.")
