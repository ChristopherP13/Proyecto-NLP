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
    resources: dict[str, list[dict[str, object]]] | None = None,
) -> N8nClient:
    resource_map = resources or {}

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
            resource = str(payload.get("resource", "audit"))
            calls.append((f"read:{resource}", payload))
            items = resource_map.get(resource, [])
            return httpx2.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "REQ-READ-1",
                    "status": "ok",
                    "output": "ok",
                    "data": {
                        "resource": resource,
                        "page": 1,
                        "pageSize": 100,
                        "total": len(items),
                        "items": items,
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


def _write_calls(app: AppTest) -> list[tuple[str, dict[str, object]]]:
    return [entry for entry in _recorded_calls(app) if entry[0].startswith("write:")]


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
    sup_preview_btn = next(
        b for b in app.button if b.label == "Generar vista previa de proveedor"
    )
    _ = sup_preview_btn.click().run()

    assert [entry[0] for entry in _write_calls(app)] == ["write:preview"]
    assert "pending_write_preview" in app.session_state
    assert not any("Generar vista previa" in b.label for b in app.button)

    # Submit commit without checking confirmation checkbox -> ZERO commit requests
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    confirm_btn = next(
        b for b in app.button if b.label == "Confirmar y ejecutar escritura"
    )
    _ = confirm_btn.click().run()
    assert [entry[0] for entry in _write_calls(app)] == ["write:preview"]
    assert len(app.warning) == 1

    # Submit commit with checked box but wrong Admin password -> ZERO commit requests
    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("wrong-pass")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert [entry[0] for entry in _write_calls(app)] == ["write:preview"]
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
    final_writes = _write_calls(app)
    assert [entry[0] for entry in final_writes] == [
        "write:preview",
        "write:commit",
    ]
    commit_payload = final_writes[1][1]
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
    _ = (
        next(b for b in app.button if b.label == "Generar vista previa de proveedor")
        .click()
        .run()
    )
    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert any("Resultado incierto" in w.value for w in app.warning)


def test_operations_cancel_active_order_from_live_selector(tmp_path: Path) -> None:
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
orders = [
    {{
        "order_id": "ORD-ACT-1",
        "status": "confirmed",
        "total": "2100000",
        "currency_code": "COP",
    }},
    {{
        "order_id": "ORD-SHIP-1",
        "status": "shipped",
        "total": "900000",
        "currency_code": "COP",
    }},
]
client = build_write_and_chat_client(
    st.session_state["calls"], resources={{"orders": orders}}
)
store = UserStore(path=Path({str(users_file)!r}), env_admin_hash={adm_hash!r})
adm = AuthenticatedUser(
    username="admin", display_name="Admin", role="admin", source="env_admin"
)
render_operations(client, store, adm, "adm-session-xyz")
"""
    ).run()
    assert not app.exception
    order_selector = app.selectbox(key="ops_delete_order_select")
    assert len(order_selector.options) == 1
    assert order_selector.value == "ORD-ACT-1"
    assert "ORD-SHIP-1" not in order_selector.options[0]

    _ = app.button(key="ops_cancel_order_preview_btn").click().run()
    writes = _write_calls(app)
    assert [entry[0] for entry in writes] == ["write:preview"]
    assert writes[0][1]["action"] == "update_order_status"
    assert writes[0][1]["target_id"] == "ORD-ACT-1"
    assert writes[0][1]["payload"] == {
        "previous_status": "confirmed",
        "new_status": "cancelled",
    }

    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("wrong").run()
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert [entry[0] for entry in _write_calls(app)] == ["write:preview"]

    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert [entry[0] for entry in _write_calls(app)] == [
        "write:preview",
        "write:commit",
    ]


def test_operations_deactivate_active_supplier_from_live_selector(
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
suppliers = [
    {{
        "supplier_id": "SUP-ACT-1",
        "nombre": "Ciclos Vigentes S.A.S.",
        "status": "active",
        "pais": "CO",
        "currency_code": "COP",
        "source": "business_sheet",
    }},
    {{
        "supplier_id": "SUP-OFF-1",
        "nombre": "Proveedor Inactivo",
        "status": "inactive",
        "pais": "CO",
        "currency_code": "COP",
    }},
]
client = build_write_and_chat_client(
    st.session_state["calls"], resources={{"suppliers": suppliers}}
)
store = UserStore(path=Path({str(users_file)!r}), env_admin_hash={adm_hash!r})
adm = AuthenticatedUser(
    username="admin", display_name="Admin", role="admin", source="env_admin"
)
render_operations(client, store, adm, "adm-session-xyz")
"""
    ).run()
    assert not app.exception
    supplier_selector = app.selectbox(key="ops_delete_supplier_select")
    assert len(supplier_selector.options) == 1
    assert supplier_selector.value == "SUP-ACT-1"
    assert "SUP-OFF-1" not in supplier_selector.options[0]

    _ = app.button(key="ops_deactivate_supplier_preview_btn").click().run()
    writes = _write_calls(app)
    assert [entry[0] for entry in writes] == ["write:preview"]
    assert writes[0][1]["action"] == "upsert_supplier"
    assert writes[0][1]["target_id"] == "SUP-ACT-1"
    assert writes[0][1]["payload"] == {
        "nombre": "Ciclos Vigentes S.A.S.",
        "status": "inactive",
        "pais": "CO",
        "currency_code": "COP",
    }

    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert [entry[0] for entry in _write_calls(app)] == [
        "write:preview",
        "write:commit",
    ]


def test_operations_offer_tab_uses_live_selectors_and_prefills_existing_offer(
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
suppliers = [
    {{
        "supplier_id": "SUP-DEMO-01",
        "nombre": "Distribuidora Andina Demo",
        "status": "active",
    }}
]
products = [
    {{
        "product_id": "AW-749",
        "nombre_espanol": "Road-150 Red, 62",
    }}
]
offers = [
    {{
        "offer_id": "OFF-DEMO-001",
        "supplier_id": "SUP-DEMO-01",
        "product_id": "AW-749",
        "unit_cost": "1850000",
        "source_currency": "COP",
        "offer_status": "active",
        "min_qty": 1,
        "max_qty": 20,
        "lead_days": 3,
        "warranty_months": 12,
        "availability": 15,
        "valid_from": "2026-01-01",
        "valid_to": "2027-12-31",
    }}
]
client = build_write_and_chat_client(
    st.session_state["calls"],
    resources={{"suppliers": suppliers, "products": products, "offers": offers}},
)
store = UserStore(path=Path({str(users_file)!r}), env_admin_hash={adm_hash!r})
adm = AuthenticatedUser(
    username="admin", display_name="Admin", role="admin", source="env_admin"
)
render_operations(client, store, adm, "adm-session-xyz")
"""
    ).run()
    assert not app.exception
    assert app.selectbox(key="ops_off_sup").value == "SUP-DEMO-01"
    assert app.selectbox(key="ops_off_prod").value == "AW-749"

    _ = app.selectbox(key="ops_off_existing_select").set_value("OFF-DEMO-001").run()
    assert app.text_input(key="ops_off_id").value == "OFF-DEMO-001"
    assert app.text_input(key="ops_off_cost").value == "1850000"

    _ = (
        next(b for b in app.button if b.label == "Generar vista previa de oferta")
        .click()
        .run()
    )
    writes = _write_calls(app)
    assert [entry[0] for entry in writes] == ["write:preview"]
    assert writes[0][1]["action"] == "upsert_offer"
    assert writes[0][1]["target_id"] == "OFF-DEMO-001"


def test_operations_deactivate_active_offer_from_live_selector(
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
offers = [
    {{
        "offer_id": "OFF-ACT-1",
        "supplier_id": "SUP-DEMO-01",
        "product_id": "AW-749",
        "unit_cost": "440.00",
        "source_currency": "USD",
        "offer_status": "active",
        "min_qty": 1,
        "valid_from": "2026-01-01",
        "valid_to": "2027-12-31",
    }},
    {{
        "offer_id": "OFF-OFF-1",
        "supplier_id": "SUP-DEMO-01",
        "product_id": "AW-749",
        "unit_cost": "100",
        "source_currency": "USD",
        "offer_status": "inactive",
        "min_qty": 1,
        "valid_from": "2026-01-01",
        "valid_to": "2027-12-31",
    }},
]
client = build_write_and_chat_client(
    st.session_state["calls"], resources={{"offers": offers}}
)
store = UserStore(path=Path({str(users_file)!r}), env_admin_hash={adm_hash!r})
adm = AuthenticatedUser(
    username="admin", display_name="Admin", role="admin", source="env_admin"
)
render_operations(client, store, adm, "adm-session-xyz")
"""
    ).run()
    assert not app.exception
    offer_selector = app.selectbox(key="ops_delete_offer_select")
    assert len(offer_selector.options) == 1
    assert offer_selector.value == "OFF-ACT-1"
    assert "OFF-OFF-1" not in offer_selector.options[0]

    _ = app.button(key="ops_deactivate_offer_preview_btn").click().run()
    writes = _write_calls(app)
    assert [entry[0] for entry in writes] == ["write:preview"]
    assert writes[0][1]["action"] == "upsert_offer"
    assert writes[0][1]["target_id"] == "OFF-ACT-1"
    assert writes[0][1]["payload"] == {
        "supplier_id": "SUP-DEMO-01",
        "product_id": "AW-749",
        "unit_cost": "440.00",
        "source_currency": "USD",
        "offer_status": "inactive",
        "min_qty": 1,
        "valid_from": "2026-01-01",
        "valid_to": "2027-12-31",
    }

    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("wrong").run()
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert [entry[0] for entry in _write_calls(app)] == ["write:preview"]

    _ = app.checkbox(key="ops_confirm_checkbox").check()
    _ = app.text_input(key="ops_admin_pwd").set_value("adm-secret")
    _ = (
        next(b for b in app.button if b.label == "Confirmar y ejecutar escritura")
        .click()
        .run()
    )
    assert [entry[0] for entry in _write_calls(app)] == [
        "write:preview",
        "write:commit",
    ]


def test_operations_preview_discard_returns_to_tabs(tmp_path: Path) -> None:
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
    _ = app.text_input(key="ops_sup_id").set_value("SUP-DISC-1")
    _ = app.text_input(key="ops_sup_name").set_value("Proveedor Descartado")
    _ = (
        next(b for b in app.button if b.label == "Generar vista previa de proveedor")
        .click()
        .run()
    )
    assert "pending_write_preview" in app.session_state
    assert not any("Generar vista previa" in b.label for b in app.button)

    _ = app.button(key="ops_discard_preview").click().run()
    assert "pending_write_preview" not in app.session_state
    assert any(b.label == "Generar vista previa de proveedor" for b in app.button)
    assert [entry[0] for entry in _write_calls(app)] == ["write:preview"]
