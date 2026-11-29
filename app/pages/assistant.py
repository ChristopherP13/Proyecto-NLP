"""Administrative AI assistant page with sanitized raw grounding evidence."""

from __future__ import annotations

import secrets
from typing import TYPE_CHECKING, ClassVar

import streamlit as st
from app.components.states import read_failure
from app.services.admin_contracts import ChatRequest, JsonObject
from app.services.client_errors import N8nClientError
from app.services.users import UserRole, can_view_financials
from pydantic import BaseModel, ConfigDict, TypeAdapter

if TYPE_CHECKING:
    from app.services.n8n_client import N8nClient


class _AssistantTurn(BaseModel):
    """Persisted turn shown inside the administrative assistant history."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    prompt: str
    output: str
    status: str
    request_id: str
    raw_response: JsonObject


def _active_session_id(default_session_id: str) -> str:
    if "assistant_session_id" not in st.session_state:
        prefix = f"crm-{default_session_id[:24]}"
        st.session_state["assistant_session_id"] = prefix
    return TypeAdapter(str).validate_python(st.session_state["assistant_session_id"])


def _load_turns() -> list[_AssistantTurn]:
    if "assistant_messages" not in st.session_state:
        return []
    return TypeAdapter(list[_AssistantTurn]).validate_python(
        st.session_state["assistant_messages"]
    )


def render_assistant(
    client: N8nClient,
    session_id: str,
    role: UserRole,
) -> None:
    """Render the admin chat assistant with grounding evidence and raw JSON."""
    with st.container(horizontal_alignment="center"), st.container(width=1440):
        _ = st.title("Asistente administrativo")
        if not can_view_financials(role):
            _ = st.error(
                "El asistente administrativo es exclusivo para el rol Administrador."
            )
            return

        active_session_id = _active_session_id(session_id)
        turns = _load_turns()

        header_left, header_right = st.columns([3, 1], vertical_alignment="center")
        with header_left:
            subtitle = "Consulta catálogo, ofertas vigentes y pedidos con trazabilidad."
            _ = st.markdown(subtitle)
            _ = st.caption(f"Sesión activa: `{active_session_id}`")
        with header_right:
            if st.button(
                "Nueva conversación",
                icon=":material/refresh:",
                width="stretch",
                key="assistant_new_session",
            ):
                st.session_state["assistant_session_id"] = f"crm-{secrets.token_hex(8)}"
                st.session_state["assistant_messages"] = []
                st.rerun()

        if not turns:
            _ = st.info(
                "Escribe una consulta para iniciar el historial de esta sesión."
            )

        for turn in turns:
            with st.chat_message("user"):
                _ = st.markdown(turn.prompt)
            with st.chat_message("assistant"):
                _ = st.markdown(turn.output)
                badge_color = "green" if turn.status == "ok" else "orange"
                _ = st.badge(f"Estado: {turn.status}", color=badge_color)
                _ = st.caption(f"Solicitud: `{turn.request_id}`")
                with st.expander("Evidencia de grounding y JSON crudo saneado"):
                    _ = st.json(turn.raw_response)

        prompt = st.chat_input(
            "Consulta catálogo, ofertas vigentes, inventario o pedidos...",
            key="assistant_chat_input",
        )
        if not prompt or not prompt.strip():
            return

        clean_prompt = prompt.strip()
        try:
            response = client.chat(
                ChatRequest(sessionId=active_session_id, chatInput=clean_prompt)
            )
        except N8nClientError as error:
            read_failure(error)
            return

        new_turn = _AssistantTurn(
            prompt=clean_prompt,
            output=response.output,
            status=response.status,
            request_id=response.request_id,
            raw_response=response.model_dump(mode="json", by_alias=True),
        )
        turns.append(new_turn)
        st.session_state["assistant_messages"] = [
            item.model_dump(mode="json") for item in turns
        ]
        st.rerun()
