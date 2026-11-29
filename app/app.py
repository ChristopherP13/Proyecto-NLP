"""Private multi-role internal Streamlit application."""

from __future__ import annotations

import secrets
from pathlib import Path

import streamlit as st
from app.components.states import read_failure
from app.pages.assistant import render_assistant
from app.pages.dashboard import render_dashboard
from app.pages.operations import render_operations
from app.pages.records import render_records
from app.pages.statistics import render_statistics
from app.pages.users import render_users
from app.services.client_errors import N8nClientError
from app.services.n8n_client import N8nClient
from app.services.users import (
    ROLE_LABELS,
    AuthenticatedUser,
    UserStore,
    can_manage_orders,
    can_manage_users,
    can_view_financials,
)
from pydantic import TypeAdapter


def _render_login(store: UserStore) -> None:
    with (
        st.container(horizontal_alignment="center"),
        st.container(width=480, border=True),
    ):
        _ = st.title("Acceso al CRM")
        _ = st.markdown(
            "Inicia sesión con tu usuario interno para consultar operación y catálogo."
        )
        if not store.has_any_configured_user():
            _ = st.warning("Falta configurar la credencial administrativa local.")
            return

        with st.form("admin_login", clear_on_submit=True):
            username = st.text_input(
                "Usuario",
                value="",
                autocomplete="off",
                placeholder="Ingresa tu usuario",
                help="Usuario interno asignado por el Administrador.",
            )
            password = st.text_input(
                "Contraseña",
                value="",
                type="password",
                autocomplete="off",
                placeholder="Ingresa tu contraseña",
                help="Las credenciales se validan localmente mediante scrypt.",
            )
            submitted = st.form_submit_button(
                "Iniciar sesión",
                type="primary",
                icon=":material/login:",
                width="stretch",
            )
        if submitted:
            user = store.authenticate(username, password)
            if user is not None:
                st.session_state.admin_session_id = f"adm-{secrets.token_urlsafe(24)}"
                st.session_state.auth_user = user.model_dump()
                st.rerun()
            else:
                _ = st.error("Usuario o contraseña incorrectos.")


def main() -> None:
    """Render the role-aware internal CRM application."""
    st.set_page_config(
        page_title="PymePilot CRM",
        page_icon=":material/pedal_bike:",
        layout="wide",
    )
    _ = st.html(Path(__file__).with_name("touch-targets.css"))
    store = UserStore.from_environment()

    if (
        not store.has_any_configured_user()
        or "admin_session_id" not in st.session_state
        or "auth_user" not in st.session_state
    ):
        st.navigation(
            [
                st.Page(
                    lambda: _render_login(store),
                    title="Acceso al CRM",
                    icon=":material/lock:",
                    url_path="login",
                    default=True,
                )
            ],
            position="sidebar",
        ).run()
        return

    session_id = TypeAdapter(str).validate_python(st.session_state["admin_session_id"])
    current_user = AuthenticatedUser.model_validate(st.session_state["auth_user"])

    _ = st.sidebar.markdown("### :material/pedal_bike: PymePilot CRM")
    _ = st.sidebar.caption(f"Sesión: {current_user.display_name}")
    _ = st.sidebar.badge(
        ROLE_LABELS[current_user.role],
        icon=":material/verified_user:",
        color="blue" if current_user.role == "admin" else "green",
    )
    if st.sidebar.button(
        "Cerrar sesión",
        icon=":material/logout:",
        width="stretch",
    ):
        st.session_state.clear()
        st.rerun()

    try:
        with N8nClient.from_environment() as client:
            pages = [
                st.Page(
                    lambda: render_dashboard(client, session_id, current_user.role),
                    title="Dashboard",
                    icon=":material/dashboard:",
                    url_path="dashboard",
                    default=True,
                ),
                st.Page(
                    lambda: render_records(client, session_id, current_user.role),
                    title="Registros",
                    icon=":material/table_view:",
                    url_path="registros",
                ),
                st.Page(
                    lambda: render_statistics(client, session_id, current_user.role),
                    title="Estadísticas",
                    icon=":material/analytics:",
                    url_path="estadisticas",
                ),
            ]
            if can_view_financials(current_user.role):
                pages.append(
                    st.Page(
                        lambda: render_assistant(client, session_id, current_user.role),
                        title="Asistente",
                        icon=":material/smart_toy:",
                        url_path="asistente",
                    )
                )
            if can_manage_orders(current_user.role):
                pages.append(
                    st.Page(
                        lambda: render_operations(
                            client, store, current_user, session_id
                        ),
                        title="Operaciones",
                        icon=":material/edit_note:",
                        url_path="operaciones",
                    )
                )
            if can_manage_users(current_user.role):
                pages.append(
                    st.Page(
                        lambda: render_users(store, current_user),
                        title="Usuarios",
                        icon=":material/manage_accounts:",
                        url_path="usuarios",
                    )
                )
            st.navigation(pages).run()
    except N8nClientError as error:
        read_failure(error)
