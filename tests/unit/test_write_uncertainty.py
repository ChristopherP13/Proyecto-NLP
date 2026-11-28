from __future__ import annotations

import secrets
from typing import TYPE_CHECKING, Literal, assert_never

import httpx2
import pytest
from app.services.admin_write import SupplierPayload, WriteRequest, WriteResponse
from app.services.n8n_client import ClientSettings, N8nClient, N8nClientError
from pydantic import SecretStr

if TYPE_CHECKING:
    from httpx2 import Request, Response


@pytest.mark.parametrize("failure_mode", ["timeout", "invalid", "server_error"])
def test_ambiguous_commit_is_reported_as_uncertain_without_retry(
    failure_mode: Literal["timeout", "invalid", "server_error"],
) -> None:
    requests: list[str] = []

    def timeout(request: Request) -> Response:
        requests.append(request.url.path)
        match failure_mode:
            case "timeout":
                message = "deadline"
                raise httpx2.ReadTimeout(message, request=request)
            case "invalid":
                return httpx2.Response(200, json={"unexpected": "response"})
            case "server_error":
                return httpx2.Response(503)
        assert_never(failure_mode)

    operation = WriteRequest(
        admin_session="admin-qa",
        action="upsert_supplier",
        target_id="SUP-1",
        target_version=1,
        payload=SupplierPayload(nombre="Proveedor", status="active"),
    )
    preview = WriteResponse.model_validate(
        {
            "schemaVersion": "1.0",
            "requestId": "preview-1",
            "status": "proposal_ready",
            "output": "Vista previa",
            "data": {
                "previewId": "PRV-1",
                "action": "upsert_supplier",
                "targetId": "SUP-1",
                "targetVersion": 1,
                "payload": {"nombre": "Proveedor", "status": "active"},
            },
            "evidence": [],
            "requiresConfirmation": True,
        }
    )
    settings = ClientSettings(
        base_url="http://n8n:5678/webhook/v1/admin",
        service_token=SecretStr(secrets.token_urlsafe(24)),
    )
    with (
        N8nClient(settings, transport=httpx2.MockTransport(timeout)) as client,
        pytest.raises(N8nClientError) as failure,
    ):
        _ = client.commit(operation, preview, confirmed=True)

    assert failure.value.code == "WRITE_UNCERTAIN"
    assert requests == ["/webhook/v1/admin/write"]
