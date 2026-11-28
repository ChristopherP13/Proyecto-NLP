"""Presentation of distinct CRM read states."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal, assert_never

import streamlit as st

if TYPE_CHECKING:
    from app.services.client_errors import N8nClientError

type ReadState = Literal[
    "loading", "empty", "error", "offline", "configuration", "ready"
]


def read_state(state: ReadState) -> None:
    """Render request feedback without treating unknown data as empty."""
    match state:
        case "loading":
            _ = st.info("Cargando datos desde n8n...")
            return
        case "empty":
            _ = st.info("No hay registros. Cambia los filtros y vuelve a consultar.")
            return
        case "error":
            _ = st.error("Consulta fallida. Revisa los filtros y reintenta.")
            return
        case "offline":
            _ = st.warning("Servicio no disponible. Comprueba la conexión y reintenta.")
            return
        case "configuration":
            _ = st.error("Falta configurar la conexión privada con n8n.")
            return
        case "ready":
            _ = st.success("Consulta completada.")
            return
    assert_never(state)


def read_failure(error: N8nClientError) -> None:
    """Render a categorized read failure and its safe client details."""
    if error.code.startswith("CLIENT_CONFIGURATION"):
        read_state("configuration")
    elif error.code in {"N8N_TIMEOUT", "N8N_UNAVAILABLE"}:
        read_state("offline")
    else:
        read_state("error")
    detail = error.message
    if error.status_code is not None:
        detail = f"{detail} (HTTP {error.status_code})"
    _ = st.text(detail)
