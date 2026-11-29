"""UI tests for CRM-02 assistant grounding and confirmed write operations."""

from __future__ import annotations

from typing import TYPE_CHECKING

import httpx2
from app.services.admin_contracts import ClientSettings
from app.services.auth import password_verifier
from app.services.n8n_client import N8nClient
from app.services.users import UserStore
from pydantic import SecretStr, TypeAdapter
from streamlit.testing.v1 import AppTest

if TYPE_CHECKING:
    from pathlib import Path

_PAYLOAD_ADAPTER = TypeAdapter(dict[str, object])
_STR_ADAPTER = TypeAdapter(str)
_CALLS_ADAPTER = TypeAdapter(list[tuple[str, dict[str, object]]])


def build_write_and_chat_client(
    calls: list[tuple[str, dict[str, object]]],
    *,
    fail_commit: bool = False,
) -> N8nClient:
    def _handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path.endswith("/chat"):
            payload = _PAYLOAD_ADAPTER.validate_json(request.content)
            calls.append(("chat", payload))
            return httpx2.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "REQ-CHAT-1",
                    "status": "ok",
                    "output": "Respuesta verificada en Sheets.",
                    "data": {"sessionId": payload["sessionId"], "channel": "admin"},
                    "evidence": [
                        {
                            "step": 1,
                            "tool": "Leer_Ofertas_Sheets",
                            "toolInput": "token_hint=secret-ignored",
                            "observationPreview": "OFF-DEMO-001",
                        }
                    ],
                    "requiresConfirmation": False,
                },
            )
        if path.endswith("/read"):
            payload = _PAYLOAD_ADAPTER.validate_json(request.content)
            calls.append(("read", payload))
            return httpx2.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "REQ-AUDIT-1",
                    "status": "ok",
                    "output": "ok",
                    "data": {
                        "resource": "audit",
                        "page": 1,
                        "pageSize": 100,
                        "total": 0,
                        "items": [],
                    },
                    "evidence": [],
                    "requiresConfirmation": False,
                },
            )
        payload = _PAYLOAD_ADAPTER.validate_json(request.content)
        mode = str(payload.get("mode", ""))
        calls.append((f"write:{mode}", payload))
        if mode == "preview":
            return httpx2.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "REQ-PREV-1",
                    "status": "proposal_ready",
                    "output": "Vista previa lista.",
                    "data": {
                        "previewId": "PRV-11111111-1111-4111-8111-111111111111",
                        "action": payload["action"],
                        "targetId": payload["target_id"],
                        "targetVersion": payload["target_version"],
                        "payloadHash": "a" * 64,
                        "expiresAt": "2099-01-01T00:00:00Z",
                        "payload": payload["payload"],
                    },
                    "evidence": [],
                    "requiresConfirmation": True,
                },
            )
        if fail_commit:
            return httpx2.Response(500, json={"output": "Fallo en escritor."})
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "REQ-COM-1",
                "status": "confirmed",
                "output": "Escritura confirmada en Google Sheets.",
                "data": {
                    "operationId": "OP-22222222-2222-4222-8222-222222222222",
                    "writerStatus": "succeeded",
                },
                "evidence": [],
                "requiresConfirmation": False,
            },
        )

    return N8nClient(
        ClientSettings(
            base_url="http://n8n:5678/webhook/v1/admin",
            service_token=SecretStr("test-token"),
        ),
        transport=httpx2.MockTransport(_handler),
    )


def _recorded_calls(app: AppTest) -> list[tuple[str, dict[str, object]]]:
    return _CALLS_ADAPTER.validate_python(app.session_state["calls"])


def test_crm02_assistant_and_operations_block_non_admin(tmp_path: Path) -> None:
    users_file = tmp_path / "users.json"
    app = AppTest.from_string(
        f"""
from pathlib import Path
from app.pages.assistant import render_assistant
from app.pages.operations import render_operations
from app.services.auth import password_verifier
from app.services.users import AuthenticatedUser, UserStore
from tests.ui.test_crm_write_and_assistant import build_write_and_chat_client

calls = []
client = build_write_and_chat_client(calls)
store = UserStore(
    path=Path({str(users_file)!r}), env_admin_hash=password_verifier("adm")
)
op = AuthenticatedUser(
    username="operador1", display_name="Op", role="operator", source="local_store"
)
render_assistant(client, "adm-session-1", op.role)
render_operations(client, store, op, "adm-session-1")
assert calls == []
"""
    ).run()
    assert not app.exception
    assert len(app.error) == 2


def test_assistant_preserves_session_displays_sanitized_json_and_rotates() -> None:
    app = AppTest.from_string(
        """
import streamlit as st
from app.pages.assistant import render_assistant
from tests.ui.test_crm_write_and_assistant import build_write_and_chat_client

if "calls" not in st.session_state:
    st.session_state["calls"] = []
client = build_write_and_chat_client(st.session_state["calls"])
render_assistant(client, "adm-fixed-session", "admin")
"""
    ).run()
    assert not app.exception
    _ = app.chat_input(key="assistant_chat_input").set_value("Consulta ofertas").run()
    assert not app.exception
    first_session = _STR_ADAPTER.validate_python(
        app.session_state["assistant_session_id"]
    )
    _ = app.chat_input(key="assistant_chat_input").set_value("Y garantías?").run()
    calls = _recorded_calls(app)
    assert len(calls) == 2
    assert calls[0][1]["sessionId"] == first_session
    assert calls[1][1]["sessionId"] == first_session
    assert len(app.json) == 2
    assert "[REDACTADO]" in app.json[0].value

    _ = app.button(key="assistant_new_session").click().run()
    rotated_session = _STR_ADAPTER.validate_python(
        app.session_state["assistant_session_id"]
    )
    assert rotated_session != first_session
    assert app.session_state["assistant_messages"] == []


def test_operations_requires_checkbox_and_admin_password_before_commit(
    tmp_path: Path,
) -> None:
    users_file = tmp_path / "users.json"
    adm_hash = password_verifier("adm-secret")
    _ = UserStore(path=users_file, env_admin_hash=adm_hash)

    app = AppTest.from_string(
        f"""
from pathlib import Path
import streamlit as st
from app.pages.operations import render_operations
from app.services.users import AuthenticatedUser, UserStore
from tests.ui.test_crm_write_and_assistant import build_write_and_chat_client

if "calls" not in st.session_state:
    st.session_state["calls"] = []
client = build_write_and_chat_client(st.session_state["calls"])
store = UserStore(path=Path({str(users_file)!r}), env_admin_hash={adm_hash!r})
adm = AuthenticatedUser(
    username="admin", display_name="Admin", role="admin", source="env_admin"
)
render_operations(client, store, adm, "adm-session-xyz")
"""
    ).run()
    assert not app.exception

    _ = app.text_input(key="ops_sup_id").set_value("SUP-TEST-1")
    _ = app.text_input(key="ops_sup_name").set_value("Proveedor Prueba")
    preview_buttons = [b for b in app.button if b.label == "Generar vista previa"]
    _ = preview_buttons[1].click().run()

    calls = _recorded_calls(app)
    assert [entry[0] for entry in calls] == ["read", "read", "write:preview"]
    assert "pending_write_preview" in app.session_state

    # Submit commit without checking confirmation checkbox -> ZERO commit requests
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    confirm_btn = next(
        b for b in app.button if b.label == "Confirmar y ejecutar escritura"
    )
    _ = confirm_btn.click().run()
    assert [entry[0] for entry in _recorded_calls(app)] == [
        "read",
        "read",
        "write:preview",
    ]
    assert len(app.warning) == 1

    # Submit commit with checked box but wrong Admin password -> ZERO commit requests
    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("wrong-pass")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert [entry[0] for entry in _recorded_calls(app)] == [
        "read",
        "read",
        "write:preview",
    ]
    assert len(app.error) == 1

    # Submit commit with checked box and valid Admin password -> exactly 1 commit
    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert not app.exception
    final_calls = _recorded_calls(app)
    assert [entry[0] for entry in final_calls] == [
        "read",
        "read",
        "write:preview",
        "write:commit",
    ]
    commit_payload = final_calls[3][1]
    assert commit_payload["confirmed"] is True
    assert commit_payload["preview_id"] == "PRV-11111111-1111-4111-8111-111111111111"
    assert "pending_write_preview" not in app.session_state
    assert any("OP-22222222" in s.value for s in app.success)


def test_operations_reports_uncertain_write_without_clearing_preview(
    tmp_path: Path,
) -> None:
    users_file = tmp_path / "users.json"
    adm_hash = password_verifier("adm-secret")
    _ = UserStore(path=users_file, env_admin_hash=adm_hash)

    app = AppTest.from_string(
        f"""
from pathlib import Path
import streamlit as st
from app.pages.operations import render_operations
from app.services.users import AuthenticatedUser, UserStore
from tests.ui.test_crm_write_and_assistant import build_write_and_chat_client

if "calls" not in st.session_state:
    st.session_state["calls"] = []
client = build_write_and_chat_client(st.session_state["calls"], fail_commit=True)
store = UserStore(path=Path({str(users_file)!r}), env_admin_hash={adm_hash!r})
adm = AuthenticatedUser(
    username="admin", display_name="Admin", role="admin", source="env_admin"
)
render_operations(client, store, adm, "adm-session-xyz")
"""
    ).run()
    _ = app.text_input(key="ops_sup_id").set_value("SUP-TEST-1")
    _ = app.text_input(key="ops_sup_name").set_value("Proveedor Prueba")
    _ = [b for b in app.button if b.label == "Generar vista previa"][1].click().run()
    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert any("Resultado incierto" in w.value for w in app.warning)
