"""Security tests for confirmation binding, actor tampering, and replay guards."""

from __future__ import annotations

from pathlib import Path
from typing import Final

import httpx2
import pytest
from app.services.admin_contracts import ClientSettings
from app.services.admin_write import (
    OrderStatusPayload,
    SupplierPayload,
    WriteRequest,
    WriteResponse,
    confirmed_commit,
)
from app.services.client_errors import N8nClientError
from app.services.n8n_client import N8nClient
from pydantic import SecretStr

REPOSITORY_ROOT: Final[Path] = Path(__file__).resolve().parents[2]


def _sample_write_request(version: int = 1) -> WriteRequest:
    return WriteRequest(
        admin_session="adm-sec-session",
        action="upsert_supplier",
        target_id="SUP-SEC-1",
        target_version=version,
        payload=SupplierPayload(nombre="Proveedor Seguro", status="active"),
    )


def _sample_preview(request: WriteRequest) -> WriteResponse:
    return WriteResponse(
        schemaVersion="1.0",
        requestId="REQ-PREV-SEC",
        status="proposal_ready",
        output="Vista previa lista.",
        data={
            "previewId": "PRV-11111111-1111-4111-8111-111111111111",
            "action": request.action,
            "targetId": request.target_id,
            "targetVersion": request.target_version,
            "payload": request.payload.model_dump(mode="json", exclude_none=True),
        },
        evidence=[],
        requiresConfirmation=True,
    )


def test_confirmed_commit_blocks_missing_confirmation_and_parameter_drift() -> None:
    request = _sample_write_request(version=1)
    preview = _sample_preview(request)

    with pytest.raises(N8nClientError) as unconfirmed:
        _ = confirmed_commit(request, preview, confirmed=False)
    assert unconfirmed.value.code == "CONFIRMATION_REQUIRED"

    altered_version = _sample_write_request(version=2)
    with pytest.raises(N8nClientError) as drift_version:
        _ = confirmed_commit(altered_version, preview, confirmed=True)
    assert drift_version.value.code == "CONFIRMATION_REQUIRED"

    altered_payload = WriteRequest(
        admin_session="adm-sec-session",
        action="upsert_supplier",
        target_id="SUP-SEC-1",
        target_version=1,
        payload=SupplierPayload(nombre="Proveedor Alterado", status="active"),
    )
    with pytest.raises(N8nClientError) as drift_payload:
        _ = confirmed_commit(altered_payload, preview, confirmed=True)
    assert drift_payload.value.code == "CONFIRMATION_REQUIRED"


def test_n8n_client_commit_does_not_call_network_without_valid_preview() -> None:
    called = False

    def _handler(_request: httpx2.Request) -> httpx2.Response:
        nonlocal called
        called = True
        return httpx2.Response(500)

    client = N8nClient(
        ClientSettings(
            base_url="http://n8n:5678/webhook/v1/admin",
            service_token=SecretStr("sec-token"),
        ),
        transport=httpx2.MockTransport(_handler),
    )
    request = _sample_write_request(version=1)
    preview = _sample_preview(request)
    with pytest.raises(N8nClientError):
        _ = client.commit(request, preview, confirmed=False)
    assert called is False


def test_order_status_payload_blocks_invalid_transitions() -> None:
    with pytest.raises(ValueError, match="Transición no permitida"):
        _ = OrderStatusPayload(previous_status="confirmed", new_status="delivered")


def test_workflow_and_sql_enforce_actor_role_and_quote_order_separation() -> None:
    admin_wf = (REPOSITORY_ROOT / "n8n/workflow.json").read_text(encoding="utf-8")
    sql_guard = (REPOSITORY_ROOT / "n8n/postgres/002_write_intents.sql").read_text(
        encoding="utf-8"
    )
    tg_wf = (REPOSITORY_ROOT / "n8n/workflows/telegram-customer.json").read_text(
        encoding="utf-8"
    )

    assert "UNTRUSTED_ROLE_HEADER" in admin_wf
    assert "CONFIRMATION_REQUIRED" in admin_wf
    assert "actor_key = p.actor_key" in sql_guard
    assert "AND state = 'succeeded'" in sql_guard
    assert "reserve_customer_write" in tg_wf
    assert "Un mensaje afirmativo libre como 'si' NUNCA crea cotizacion" in tg_wf
