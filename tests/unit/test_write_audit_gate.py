from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

import httpx2
import pytest
from app.services.admin_write import SupplierPayload, WriteRequest
from app.services.n8n_client import ClientSettings, N8nClient, N8nClientError
from pydantic import SecretStr

if TYPE_CHECKING:
    from httpx2 import Request, Response


def test_stale_target_version_never_reaches_write_endpoint() -> None:
    paths: list[str] = []

    def respond(request: Request) -> Response:
        paths.append(request.url.path)
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "audit-1",
                "status": "ok",
                "output": "Consulta completada",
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

    operation = WriteRequest(
        admin_session="admin-qa",
        action="upsert_supplier",
        target_id="SUP-1",
        target_version=2,
        payload=SupplierPayload(nombre="Proveedor", status="active"),
    )
    settings = ClientSettings(
        base_url="http://n8n:5678/webhook/v1/admin",
        service_token=SecretStr(secrets.token_urlsafe(24)),
    )
    with (
        N8nClient(settings, transport=httpx2.MockTransport(respond)) as client,
        pytest.raises(N8nClientError) as failure,
    ):
        _ = client.preview(operation)

    assert failure.value.code == "VERSION_CONFLICT"
    assert paths == ["/webhook/v1/admin/read"]
