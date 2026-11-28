from __future__ import annotations

from typing import TYPE_CHECKING, Final

import httpx2
import pytest
from app.services.admin_write import OrderStatusPayload, SupplierPayload, WriteRequest
from app.services.n8n_client import (
    ChatRequest,
    ChatResponse,
    ClientSettings,
    N8nClient,
    N8nClientError,
    ReadRequest,
    ReadResponse,
)
from pydantic import AnyHttpUrl, SecretStr, TypeAdapter, ValidationError

if TYPE_CHECKING:
    from collections.abc import Callable

    from httpx2 import Request, Response

AUTH_VALUE: Final = "test-service-token"
ADMIN_BASE_URL: Final = "http://n8n:5678/webhook/v1/admin"


def _client(handler: Callable[[Request], Response]) -> N8nClient:
    return N8nClient(
        ClientSettings(
            base_url=str(TypeAdapter(AnyHttpUrl).validate_python(ADMIN_BASE_URL)),
            service_token=SecretStr(AUTH_VALUE),
        ),
        transport=httpx2.MockTransport(handler),
    )


def test_read_sends_authenticated_contract_and_parses_grounded_rows() -> None:
    def respond(request: Request) -> Response:
        assert request.method == "POST"
        assert request.url.path == "/webhook/v1/admin/read"
        assert request.headers["x-pyme-token"] == AUTH_VALUE
        assert request.read().decode() == (
            '{"schemaVersion":"1.0","sessionId":"admin-qa",'
            '"resource":"products","page":1,"pageSize":10,"search":"bike"}'
        )
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "req-1",
                "status": "ok",
                "output": "Consulta completada",
                "data": {
                    "resource": "products",
                    "page": 1,
                    "pageSize": 10,
                    "total": 1,
                    "items": [{"product_id": "AW-1", "status": "historical"}],
                },
                "evidence": [
                    {
                        "source": "business_sheet",
                        "sheet": "Products",
                        "retrievedAt": "2026-11-27T00:00:00Z",
                    }
                ],
                "requiresConfirmation": False,
            },
        )

    with _client(respond) as client:
        response = client.read(
            ReadRequest(
                sessionId="admin-qa",
                resource="products",
                page=1,
                pageSize=10,
                search="bike",
            )
        )

    assert isinstance(response, ReadResponse)
    assert response.data.items[0]["product_id"] == "AW-1"
    assert response.evidence[0].sheet == "Products"


def test_chat_sends_the_academic_session_and_input_contract() -> None:
    def respond(request: Request) -> Response:
        assert request.method == "POST"
        assert request.url.path == "/webhook/v1/admin/chat"
        assert request.headers["x-pyme-token"] == AUTH_VALUE
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "req-2",
                "status": "insufficient_data",
                "output": "No hay una oferta verificable.",
                "data": {"sessionId": "admin-qa", "channel": "admin"},
                "evidence": [],
                "requiresConfirmation": False,
            },
        )

    with _client(respond) as client:
        response = client.chat(
            ChatRequest(sessionId="admin-qa", chatInput="Compara proveedores")
        )

    assert isinstance(response, ChatResponse)
    assert response.output == "No hay una oferta verificable."
    assert response.status == "insufficient_data"


def test_read_surfaces_a_sanitized_http_error_without_service_token() -> None:
    def reject(_: Request) -> Response:
        return httpx2.Response(
            401,
            json={
                "schemaVersion": "1.0",
                "requestId": "req-3",
                "status": "error",
                "output": f"Rejected {AUTH_VALUE}",
                "data": {"errorCode": "UNAUTHORIZED"},
            },
        )

    with _client(reject) as client, pytest.raises(N8nClientError) as failure:
        _ = client.read(
            ReadRequest(sessionId="admin-qa", resource="products", page=1, pageSize=10)
        )

    assert failure.value.status_code == 401
    assert failure.value.code == "UNAUTHORIZED"
    assert AUTH_VALUE not in str(failure.value)


def test_invalid_response_shape_is_reported_as_contract_error() -> None:
    def respond(_: Request) -> Response:
        return httpx2.Response(200, json={"output": "not a v1 envelope"})

    with _client(respond) as client, pytest.raises(N8nClientError) as failure:
        _ = client.read(
            ReadRequest(sessionId="admin-qa", resource="products", page=1, pageSize=10)
        )

    assert failure.value.code == "N8N_INVALID_RESPONSE"


def test_write_requires_explicit_confirmation_before_commit() -> None:
    requests: list[str] = []

    def respond(request: Request) -> Response:
        requests.append(request.read().decode())
        if request.url.path.endswith("/read"):
            return httpx2.Response(
                200,
                json={
                    "schemaVersion": "1.0",
                    "requestId": "req-audit",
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
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "req-preview",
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
            },
        )

    request = WriteRequest(
        admin_session="admin-qa",
        action="upsert_supplier",
        target_id="SUP-1",
        target_version=1,
        payload=SupplierPayload(nombre="Proveedor", status="active"),
    )
    with _client(respond) as client:
        preview = client.preview(request)
        with pytest.raises(N8nClientError):
            _ = client.commit(request, preview, confirmed=False)

    assert len(requests) == 2
    assert not any('"mode":"commit"' in body for body in requests)


def test_target_version_rejects_incomplete_audit_page() -> None:
    def respond(_: Request) -> Response:
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "req-audit",
                "status": "ok",
                "output": "Consulta completada",
                "data": {
                    "resource": "audit",
                    "page": 1,
                    "pageSize": 100,
                    "total": 1,
                    "items": [],
                },
                "evidence": [],
                "requiresConfirmation": False,
            },
        )

    request = WriteRequest(
        admin_session="admin-qa",
        action="upsert_supplier",
        target_id="SUP-1",
        target_version=1,
        payload=SupplierPayload(nombre="Proveedor", status="active"),
    )
    with _client(respond) as client, pytest.raises(N8nClientError) as failure:
        _ = client.preview(request)

    assert failure.value.code == "AUDIT_INCOMPLETE"


def test_service_token_is_not_forwarded_on_redirect() -> None:
    destinations: list[str] = []

    def redirect(request: Request) -> Response:
        destinations.append(str(request.url))
        return httpx2.Response(307, headers={"location": "https://example.invalid/"})

    with _client(redirect) as client, pytest.raises(N8nClientError):
        _ = client.read(
            ReadRequest(sessionId="admin-qa", resource="products", page=1, pageSize=10)
        )

    assert destinations == [f"{ADMIN_BASE_URL}/read"]


def test_action_rejects_fields_belonging_to_another_action() -> None:
    with pytest.raises(ValidationError):
        _ = WriteRequest(
            admin_session="admin-qa",
            action="upsert_supplier",
            target_id="SUP-1",
            target_version=1,
            payload=OrderStatusPayload(
                previous_status="confirmed", new_status="preparing"
            ),
        )
