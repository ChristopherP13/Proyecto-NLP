"""Read-only period statistics and catalog distribution with provenance."""

from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
from math import isfinite
from typing import TYPE_CHECKING, Protocol

import streamlit as st
from app.components.formatting import (
    format_currency_amount,
    friendly_source,
    friendly_status,
)
from app.pages.dashboard import load_metrics, period_input
from app.services.admin_contracts import ReadRequest
from app.services.client_errors import N8nClientError
from app.services.read_pages import read_all
from app.services.users import UserRole, can_view_financials

if TYPE_CHECKING:
    from collections.abc import Sequence
    from datetime import date

    from app.services.admin_contracts import JsonObject
    from app.services.dashboard_metrics import Metric, Point
    from app.services.n8n_client import N8nClient
    from streamlit.delta_generator import DeltaGenerator


class _DataElements(Protocol):
    def table(
        self,
        data: list[dict[str, str | int]],
        *,
        hide_index: bool | None = None,
        alt: str | None = None,
    ) -> DeltaGenerator: ...

    def line_chart(
        self,
        data: dict[str, list[date] | list[float]],
        *,
        x: str,
        y: str,
        y_label: str,
        alt: str | None = None,
    ) -> DeltaGenerator: ...

    def bar_chart(
        self,
        data: dict[str, list[str] | list[int]],
        *,
        x: str,
        y: str,
        y_label: str,
        alt: str | None = None,
    ) -> DeltaGenerator: ...


elements: _DataElements = st

SERIES_NAMES: dict[str, str] = {
    "quoted": "Cotizaciones",
    "profit": "Utilidad estimada",
    "active": "Pedidos activos",
    "delivered": "Pedidos entregados",
}


def render_statistics(
    client: N8nClient, session_id: str, role: UserRole = "admin"
) -> None:
    """Show catalog breakdown and daily commercial amounts with provenance."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _render_statistics_content(client, session_id, role)


def _format_series_option(group: tuple[Metric, str, str, str]) -> str:
    metric, currency, source, status = group
    return f"{SERIES_NAMES[metric]} · {currency} · {friendly_status(status)} ({source})"


def _load_catalog_snapshot(
    client: N8nClient, session_id: str, role: UserRole
) -> tuple[tuple[JsonObject, ...], tuple[JsonObject, ...]]:
    products_items: tuple[JsonObject, ...] = ()
    offers_items: tuple[JsonObject, ...] = ()
    try:
        products_resp = read_all(
            client,
            ReadRequest(
                sessionId=session_id, resource="products", page=1, pageSize=100
            ),
        )
        products_items = products_resp.items
        if role != "viewer":
            offers_resp = read_all(
                client,
                ReadRequest(
                    sessionId=session_id, resource="offers", page=1, pageSize=100
                ),
            )
            offers_items = offers_resp.items
    except N8nClientError:
        return ((), ())
    return (products_items, offers_items)


def _render_catalog_tab(
    products_items: tuple[JsonObject, ...],
    offers_items: tuple[JsonObject, ...],
    role: UserRole,
) -> None:
    _ = st.subheader("Distribución del catálogo y ofertas")
    snapshot_msg = (
        "Instantánea actual del catálogo y ofertas vigentes en Google Sheets."
    )
    _ = st.caption(f"{snapshot_msg} No depende del filtro de periodo.")
    if not products_items and not offers_items:
        _ = st.info("No hay filas de catálogo u ofertas disponibles en esta consulta.")
        return

    if products_items:
        counts: Counter[str] = Counter()
        for row in products_items:
            sub = str(
                row.get("subcategoria") or row.get("categoria") or "Sin categoría"
            )
            counts[sub] += 1
        sorted_subs = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))
        with st.container(border=True):
            _ = st.markdown("**Productos por subcategoría**")
            _ = elements.bar_chart(
                {
                    "Subcategoría": [k for k, _ in sorted_subs],
                    "Productos": [v for _, v in sorted_subs],
                },
                x="Subcategoría",
                y="Productos",
                y_label="Cantidad",
                alt="Distribución de productos por subcategoría",
            )
            _ = elements.table(
                [
                    {"Subcategoría": sub, "Productos": count}
                    for sub, count in sorted_subs
                ],
                hide_index=True,
                alt="Conteo de productos por subcategoría",
            )

    if offers_items:
        offer_rows: list[dict[str, str | int]] = []
        for row in offers_items:
            src_label, _ = friendly_source(str(row.get("source") or ""))
            entry: dict[str, str | int] = {
                "Oferta": str(row.get("offer_id") or "—"),
                "Producto": str(row.get("product_id") or "—"),
                "Moneda": str(row.get("source_currency") or "—"),
                "Disponibilidad": str(row.get("availability") or "—"),
                "Entrega (días)": str(row.get("lead_days") or "—"),
                "Garantía (meses)": str(row.get("warranty_months") or "—"),
                "Estado": friendly_status(str(row.get("offer_status") or "")),
                "Origen": src_label,
            }
            if can_view_financials(role) and row.get("unit_cost") not in (None, ""):
                try:
                    cost_dec = Decimal(str(row.get("unit_cost")))
                    entry["Costo unitario"] = format_currency_amount(
                        str(row.get("source_currency") or "COP"), cost_dec
                    )
                except InvalidOperation:
                    entry["Costo unitario"] = str(row.get("unit_cost"))
            offer_rows.append(entry)
        with st.container(border=True):
            _ = st.markdown("**Ofertas de demostración / proveedor**")
            _ = elements.table(
                offer_rows,
                hide_index=True,
                alt="Resumen de ofertas de proveedores disponibles",
            )


def _render_daily_tab(points: Sequence[Point]) -> None:
    _ = st.subheader("Valores diarios")
    _ = st.caption("Cotizaciones: sale_total antes de impuestos; utilidad informada.")
    _ = st.caption("Pedidos activos excluyen cancelados y entregados.")
    if not points:
        _ = st.info("Sin valores diarios; aún no existen cotizaciones o pedidos.")
        return

    groups = sorted({(p.metric, p.currency, p.source, p.status) for p in points})
    group = st.selectbox(
        "Serie para el gráfico",
        groups,
        format_func=_format_series_option,
    )
    selected_points = [
        (p.day, p.amount)
        for p in points
        if (p.metric, p.currency, p.source, p.status) == group
    ]
    with st.container(border=True):
        _ = st.caption(
            "Gráfico aproximado; la tabla inferior conserva valores exactos."
        )
        chart_points = [(day, float(amount)) for day, amount in selected_points]
        if all(isfinite(amount) for _, amount in chart_points):
            _ = elements.line_chart(
                {
                    "Fecha": [day for day, _ in chart_points],
                    "Importe": [amount for _, amount in chart_points],
                },
                x="Fecha",
                y="Importe",
                y_label=group[1],
                alt=f"Serie diaria de {SERIES_NAMES[group[0]]} ({group[1]})",
            )
        else:
            _ = st.warning("El importe excede el rango del gráfico; consulta la tabla.")
    with st.container(border=True):
        _ = elements.table(
            [
                {
                    "Fecha": p.day.isoformat(),
                    "Indicador": SERIES_NAMES[p.metric],
                    "Moneda": p.currency,
                    "Importe": str(p.amount),
                    "Fuente": p.source,
                    "Estado": p.status,
                }
                for p in points
            ],
            hide_index=True,
            alt="Tabla exacta de valores diarios",
        )


def _render_statistics_content(
    client: N8nClient, session_id: str, role: UserRole
) -> None:
    _ = st.title("Estadísticas")
    _ = st.markdown(
        "Comportamiento del catálogo, ofertas vigentes y evolución comercial."
    )
    period = period_input("statistics_period")
    if period is None:
        return
    metrics = load_metrics(client, session_id, period)
    if metrics is None:
        return
    products_items, offers_items = _load_catalog_snapshot(client, session_id, role)

    _ = st.caption(f"Periodo: {period.start} a {period.end}. Importes sin conversión.")
    _ = st.caption("Cotizaciones por fecha comercial; pedidos por creación UTC.")

    visible_points = [
        p for p in metrics.points if can_view_financials(role) or p.metric != "profit"
    ]
    has_commercial = bool(visible_points or metrics.statuses or metrics.quote_statuses)

    tab_daily_label = ":material/show_chart: Evolución diaria"
    tab_orders_label = ":material/local_shipping: Pedidos por estado"
    tab_quotes_label = ":material/request_quote: Cotizaciones por estado"
    tab_catalog_label = ":material/inventory_2: Catálogo y ofertas"
    default_tab = tab_daily_label if has_commercial else tab_catalog_label

    tab_daily, tab_orders, tab_quotes, tab_catalog = st.tabs(
        [tab_daily_label, tab_orders_label, tab_quotes_label, tab_catalog_label],
        default=default_tab,
    )

    with tab_daily:
        _render_daily_tab(visible_points)

    with tab_orders:
        _ = st.subheader("Pedidos por estado")
        _ = st.caption("Número de pedidos por estado actual y fecha de creación.")
        if metrics.statuses:
            with st.container(border=True):
                _ = elements.table(
                    [
                        {"Estado": status, "Fuente": source, "Pedidos": count}
                        for status, source, count in metrics.statuses
                    ],
                    hide_index=True,
                    alt="Resumen de pedidos agrupados por estado y fuente",
                )
        else:
            _ = st.info(
                "Sin estados disponibles; cambia el periodo o revisa los datos."
            )

    with tab_quotes:
        _ = st.subheader("Cotizaciones por estado")
        _ = st.caption("Número de cotizaciones por estado actual y fecha comercial.")
        if metrics.quote_statuses:
            with st.container(border=True):
                _ = elements.table(
                    [
                        {"Estado": status, "Fuente": source, "Cotizaciones": count}
                        for status, source, count in metrics.quote_statuses
                    ],
                    hide_index=True,
                    alt="Resumen de cotizaciones agrupadas por estado y fuente",
                )
        else:
            _ = st.info(
                "Sin estados disponibles; cambia el periodo o revisa los datos."
            )

    with tab_catalog:
        _render_catalog_tab(products_items, offers_items, role)
