from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

import httpx2
import pytest
from app.services.admin_write import CommitRequest, SupplierPayload, WriteRequest
from app.services.n8n_client import (
    ClientSettings,
    N8nClient,
    N8nClientError,
    ReadRequest,
)
from pydantic import SecretStr

if TYPE_CHECKING:
    from httpx2 import Request, Response


def test_confirmed_commit_uses_the_exact_previewed_operation() -> None:
    sent: list[CommitRequest] = []

    def respond(request: Request) -> Response:
        if sent:
            return httpx2.Response(500)
        if request.url.path.endswith("/read"):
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
                        "total": 1,
                        "items": [
                            {
                                "operation_id": "OP-0",
                                "operation": "upsert_supplier",
                                "record_id": "SUP-1",
                                "result": "applied",
                            }
                        ],
                    },
                    "evidence": [],
                    "requiresConfirmation": False,
                },
            )
        body = request.read()
        if b'"mode":"preview"' in body:
            return httpx2.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "preview-1",
                    "status": "proposal_ready",
                    "output": "Vista previa",
                    "data": {
                        "previewId": "PRV-1",
                        "action": "upsert_supplier",
                        "targetId": "SUP-1",
                        "targetVersion": 2,
                        "payload": {"nombre": "Proveedor", "status": "active"},
                    },
                    "evidence": [],
                    "requiresConfirmation": True,
                },
            )
        sent.append(CommitRequest.model_validate_json(body))
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "commit-1",
                "status": "confirmed",
                "output": "Confirmado",
                "data": {"operationId": "OP-1", "writerStatus": "succeeded"},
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
    with N8nClient(settings, transport=httpx2.MockTransport(respond)) as client:
        preview = client.preview(operation)
        result = client.commit(operation, preview, confirmed=True)

    assert result.status == "confirmed"
    assert len(sent) == 1
    assert sent[0].preview_id == "PRV-1"
    assert sent[0].payload == operation.payload
    assert sent[0].target_version == operation.target_version


def test_target_version_counts_matching_operations_across_all_pages() -> None:
    pages: list[int] = []

    def respond(request: Request) -> Response:
        read = ReadRequest.model_validate_json(request.read())
        pages.append(read.page)
        rows = [
            {
                "operation_id": f"OP-{index}",
                "operation": "upsert_supplier",
                "record_id": "SUP-1" if index in (1, 101) else "SUP-2",
                "result": "applied",
            }
            for index in range((read.page - 1) * 100 + 1, min(read.page * 100, 101) + 1)
        ]
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "audit-1",
                "status": "ok",
                "output": "Consulta completada",
                "data": {
                    "resource": "audit",
                    "page": read.page,
                    "pageSize": 100,
                    "total": 101,
                    "items": rows,
                },
                "evidence": [],
                "requiresConfirmation": False,
            },
        )

    operation = WriteRequest(
        admin_session="admin-qa",
        action="upsert_supplier",
        target_id="SUP-1",
        target_version=1,
        payload=SupplierPayload(nombre="Proveedor", status="active"),
    )
    settings = ClientSettings(
        base_url="http://n8n:5678/webhook/v1/admin",
        service_token=SecretStr(secrets.token_urlsafe(24)),
    )
    with N8nClient(settings, transport=httpx2.MockTransport(respond)) as client:
        version = client.target_version(operation)

    assert version == 3
    assert pages == [1, 2]


def test_response_with_nested_service_credential_is_rejected() -> None:
    credential = secrets.token_urlsafe(24)

    def respond(_request: Request) -> Response:
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "read-1",
                "status": "ok",
                "output": "Consulta completada",
                "data": {
                    "resource": "products",
                    "page": 1,
                    "pageSize": 10,
                    "total": 1,
                    "items": [{"nested": {"value": credential}}],
                },
                "evidence": [],
                "requiresConfirmation": False,
            },
        )

    settings = ClientSettings(
        base_url="http://n8n:5678/webhook/v1/admin",
        service_token=SecretStr(credential),
    )
    with (
        N8nClient(settings, transport=httpx2.MockTransport(respond)) as client,
        pytest.raises(N8nClientError) as failure,
    ):
        _ = client.read(
            ReadRequest(sessionId="admin-qa", resource="products", page=1, pageSize=10)
        )

    assert failure.value.code == "N8N_UNSAFE_RESPONSE"
    assert credential not in str(failure.value)


def test_response_rejects_encoded_credential_inside_serialized_evidence() -> None:
    credential = secrets.token_urlsafe(24)
    encoded = "".join(f"\\u{ord(character):04x}" for character in credential)
    serialized_evidence = f'{{"value":"{encoded}"}}'

    def respond(_request: Request) -> Response:
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "read-1",
                "status": "ok",
                "output": "Consulta completada",
                "data": {
                    "resource": "products",
                    "page": 1,
                    "pageSize": 10,
                    "total": 1,
                    "items": [{"nested": serialized_evidence}],
                },
                "evidence": [],
                "requiresConfirmation": False,
            },
        )

    settings = ClientSettings(
        base_url="http://n8n:5678/webhook/v1/admin",
        service_token=SecretStr(credential),
    )
    with (
        N8nClient(settings, transport=httpx2.MockTransport(respond)) as client,
        pytest.raises(N8nClientError) as failure,
    ):
        _ = client.read(
            ReadRequest(sessionId="admin-qa", resource="products", page=1, pageSize=10)
        )

    assert failure.value.code == "N8N_UNSAFE_RESPONSE"
