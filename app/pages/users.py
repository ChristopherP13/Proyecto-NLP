"""Admin-only management page for internal CRM users and roles."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final, Literal, Protocol

import streamlit as st
from app.services.users import (
    ROLE_LABELS,
    AuthenticatedUser,
    UserRole,
    UserStore,
    UserSummary,
    can_manage_users,
)
from pydantic import TypeAdapter

if TYPE_CHECKING:
    from streamlit.delta_generator import DeltaGenerator


class _UsersTableWidget(Protocol):
    def dataframe(
        self,
        data: list[dict[str, str]],
        *,
        hide_index: bool | None = None,
        width: Literal["stretch", "content"] = "stretch",
        alt: str | None = None,
    ) -> DeltaGenerator: ...


_users_table: _UsersTableWidget = st
ROLE_CHOICES: Final[tuple[UserRole, ...]] = ("admin", "operator", "viewer")


def _format_role(role: UserRole) -> str:
    return ROLE_LABELS[role]


def _clear_session_keys(*keys: str) -> None:
    for key in keys:
        if key in st.session_state:
            del st.session_state[key]


def _flash_feedback() -> None:
    if "users_feedback" not in st.session_state:
        return
    message = TypeAdapter(str).validate_python(st.session_state.pop("users_feedback"))
    _ = st.success(message)


def _select_user(
    label: str, users: tuple[UserSummary, ...], *, key: str
) -> UserSummary:
    user_by_name = {item.username: item for item in users}

    def _format_username(username: str) -> str:
        item = user_by_name[username]
        return f"{item.username} — {item.display_name} ({ROLE_LABELS[item.role]})"

    usernames = tuple(item.username for item in users)
    selected_username = st.selectbox(
        label,
        usernames,
        format_func=_format_username,
        key=key,
    )
    return user_by_name[selected_username]


def _render_create_tab(store: UserStore, current_user: AuthenticatedUser) -> None:
    with st.form("create_user_form", clear_on_submit=True, border=True):
        _ = st.subheader("Crear usuario interno")
        col1, col2 = st.columns(2)
        with col1:
            username = st.text_input(
                "Usuario",
                placeholder="Ej. operador1",
                autocomplete="off",
                help="Minúsculas, números, puntos o guiones (mín. 2 caracteres).",
            )
            role = st.selectbox("Rol", ROLE_CHOICES, format_func=_format_role)
        with col2:
            display_name = st.text_input(
                "Nombre completo", placeholder="Ej. Laura Gómez"
            )
            password = st.text_input(
                "Contraseña inicial", type="password", autocomplete="off"
            )
        confirm = st.text_input(
            "Confirmar contraseña", type="password", autocomplete="off"
        )
        admin_password = st.text_input(
            "Tu contraseña de Administrador actual",
            type="password",
            autocomplete="off",
            key="create_admin_pwd",
        )
        submitted = st.form_submit_button(
            "Crear usuario", type="primary", icon=":material/person_add:"
        )
    if not submitted:
        return
    if not store.verify_admin_password(current_user.username, admin_password):
        _ = st.error("Verificación fallida: contraseña de Administrador incorrecta.")
        return
    if not password or password != confirm:
        _ = st.error("Las contraseñas no coinciden o están vacías.")
        return
    try:
        created = store.create_user(username, display_name, role, password)
    except ValueError as err:
        _ = st.error(str(err))
        return
    _clear_session_keys("create_admin_pwd")
    st.session_state["users_feedback"] = (
        f"Usuario '{created.username}' creado con rol {ROLE_LABELS[created.role]}."
    )
    st.rerun()


def _render_edit_tab(
    store: UserStore, current_user: AuthenticatedUser, users: tuple[UserSummary, ...]
) -> None:
    if not users:
        _ = st.info("No hay usuarios disponibles para editar.")
        return

    target = _select_user("Seleccionar usuario", users, key="edit_user_select")
    active_admins = sum(1 for item in users if item.active and item.role == "admin")
    is_sole_admin = target.role == "admin" and target.active and active_admins <= 1
    if is_sole_admin:
        prefix = "Este es el único Administrador activo."
        suffix = "Crea otro Administrador para editar o desactivar esta cuenta."
        _ = st.info(f"{prefix} {suffix}")
    with st.form("edit_user_form", border=True):
        _ = st.subheader(f"Editar a {target.username}")
        col1, col2 = st.columns(2)
        with col1:
            display_name = st.text_input(
                "Nombre visible", value=target.display_name, disabled=is_sole_admin
            )
            role = st.selectbox(
                "Rol asignado",
                ROLE_CHOICES,
                index=ROLE_CHOICES.index(target.role),
                format_func=_format_role,
                disabled=is_sole_admin,
            )
        with col2:
            active = st.checkbox(
                "Usuario activo", value=target.active, disabled=is_sole_admin
            )
            new_password = st.text_input(
                "Nueva contraseña (opcional)",
                type="password",
                autocomplete="off",
                placeholder="Dejar vacío para conservar la actual",
                disabled=is_sole_admin,
                key="edit_new_pwd",
            )
        admin_password = st.text_input(
            "Tu contraseña de Administrador actual",
            type="password",
            autocomplete="off",
            disabled=is_sole_admin,
            key="edit_admin_pwd",
        )
        submitted = st.form_submit_button(
            "Guardar cambios",
            type="primary",
            icon=":material/save:",
            disabled=is_sole_admin,
        )
    if not submitted or is_sole_admin:
        return
    if not store.verify_admin_password(current_user.username, admin_password):
        _ = st.error("Verificación fallida: contraseña de Administrador incorrecta.")
        return
    try:
        updated = store.update_user(
            target.username,
            display_name=display_name,
            role=role,
            active=active,
            new_password=new_password or None,
        )
    except ValueError as err:
        _ = st.error(str(err))
        return
    _clear_session_keys("edit_admin_pwd", "edit_new_pwd")
    st.session_state["users_feedback"] = (
        f"Cuenta '{updated.username}' actualizada correctamente."
    )
    st.rerun()


def _render_delete_tab(
    store: UserStore, current_user: AuthenticatedUser, users: tuple[UserSummary, ...]
) -> None:
    if not users:
        _ = st.info("No hay usuarios disponibles.")
        return

    target = _select_user(
        "Seleccionar usuario a eliminar", users, key="delete_user_select"
    )
    deletable, reason = store.can_delete_user(
        target.username, acting_username=current_user.username
    )
    if not deletable:
        _ = st.info(reason)
    with st.form("delete_user_form", clear_on_submit=True, border=True):
        _ = st.subheader(f"Eliminar a {target.username}")
        confirmed = st.checkbox(
            "Confirmo que deseo eliminar permanentemente esta cuenta",
            value=False,
            disabled=not deletable,
            key="delete_user_confirm",
        )
        admin_password = st.text_input(
            "Tu contraseña de Administrador actual",
            type="password",
            autocomplete="off",
            disabled=not deletable,
            key="delete_admin_pwd",
        )
        submitted = st.form_submit_button(
            "Eliminar usuario",
            type="primary",
            icon=":material/delete:",
            disabled=not deletable,
        )
    if not submitted or not deletable:
        return
    if not confirmed:
        _ = st.warning("Marca la casilla de confirmación antes de eliminar.")
        return
    if not store.verify_admin_password(current_user.username, admin_password):
        _ = st.error("Verificación fallida: contraseña de Administrador incorrecta.")
        return
    try:
        removed = store.delete_user(
            target.username, acting_username=current_user.username
        )
    except ValueError as err:
        _ = st.error(str(err))
        return
    _clear_session_keys(
        "delete_admin_pwd",
        "delete_user_confirm",
        "delete_user_select",
        "edit_user_select",
    )
    st.session_state["users_feedback"] = (
        f"Usuario '{removed.username}' eliminado correctamente."
    )
    st.rerun()


def render_users(store: UserStore, current_user: AuthenticatedUser) -> None:
    """Render user management exclusively for the Administrator role."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _ = st.title("Gestión de usuarios")
        if not can_manage_users(current_user.role):
            _ = st.error("Esta sección es exclusiva para el rol Administrador.")
            return

        _ = st.markdown(
            "Administra cuentas internas y roles; toda modificación pide clave Admin."
        )
        _flash_feedback()
        users = store.list_users()
        with st.container(border=True):
            _ = st.subheader("Usuarios registrados")
            rows = [
                {
                    "Usuario": u.username,
                    "Nombre": u.display_name,
                    "Rol": ROLE_LABELS[u.role],
                    "Estado": "Activo" if u.active else "Inactivo",
                    "Origen": (
                        "Variable .env" if u.source == "env_admin" else "Almacén local"
                    ),
                }
                for u in users
            ]
            _ = _users_table.dataframe(
                rows,
                hide_index=True,
                width="stretch",
                alt="Usuarios internos configurados en el CRM",
            )

        tab_create, tab_edit, tab_delete = st.tabs(
            [
                ":material/person_add: Crear usuario",
                ":material/manage_accounts: Editar",
                ":material/person_remove: Eliminar",
            ]
        )
        with tab_create:
            _render_create_tab(store, current_user)
        with tab_edit:
            _render_edit_tab(store, current_user, users)
        with tab_delete:
            _render_delete_tab(store, current_user, users)
