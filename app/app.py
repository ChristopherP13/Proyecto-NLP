"""Private administrative Streamlit application."""

from __future__ import annotations

import os
import secrets
from pathlib import Path

import streamlit as st
from app.components.states import read_failure
from app.pages.dashboard import render_dashboard
from app.pages.records import render_records
from app.pages.statistics import render_statistics
from app.services.auth import verify_password
from app.services.client_errors import N8nClientError
from app.services.n8n_client import N8nClient
from pydantic import TypeAdapter


def _render_login(verifier: str) -> None:
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _ = st.title("Acceso administrativo")
        if not verifier:
            _ = st.warning("Falta configurar la credencial administrativa local.")
            return

        with st.form("admin_login", clear_on_submit=True):
            password = st.text_input("Contraseña", type="password")
            submitted = st.form_submit_button("Iniciar sesión", type="primary")
        if submitted:
            if verify_password(password, verifier):
                st.session_state.admin_session_id = secrets.token_urlsafe(32)
                st.rerun()
            else:
                _ = st.error("Contraseña incorrecta.")


def main() -> None:
    """Render the administrative application for the current session."""
    st.set_page_config(page_title="PymePilot CRM", layout="wide")
    _ = st.html(Path(__file__).with_name("touch-targets.css"))
    verifier = os.environ.get("PYME_ADMIN_PASSWORD_HASH", "").strip()

    if not verifier or "admin_session_id" not in st.session_state:
        st.navigation(
            [
                st.Page(
                    lambda: _render_login(verifier),
                    title="Acceso administrativo",
                    url_path="login",
                    default=True,
                )
            ],
            position="sidebar",
        ).run()
        return

    session_id = TypeAdapter(str).validate_python(st.session_state["admin_session_id"])
    if st.sidebar.button("Cerrar sesión"):
        st.session_state.clear()
        st.rerun()

    try:
        with N8nClient.from_environment() as client:
            navigation = st.navigation(
                [
                    st.Page(
                        lambda: render_dashboard(client, session_id),
                        title="Dashboard",
                        url_path="dashboard",
                        default=True,
                    ),
                    st.Page(
                        lambda: render_records(client, session_id),
                        title="Registros",
                        url_path="registros",
                    ),
                    st.Page(
                        lambda: render_statistics(client, session_id),
                        title="Estadísticas",
                        url_path="estadisticas",
                    ),
                ]
            )
            navigation.run()
    except N8nClientError as error:
        read_failure(error)
