from __future__ import annotations

import secrets
from typing import TYPE_CHECKING

import httpx2
from app.services.n8n_client import ChatRequest, ClientSettings, N8nClient
from pydantic import SecretStr

if TYPE_CHECKING:
    from httpx2 import Request, Response


def test_chat_redacts_secret_fields_without_removing_grounding() -> None:
    hidden_value = secrets.token_urlsafe(24)
    answer = f"Consulta del token {secrets.token_hex(4)}"

    def respond(_request: Request) -> Response:
        return httpx2.Response(
            200,
            json={
                "schemaVersion": "1.0",
                "requestId": "req-1",
                "status": "ok",
                "output": answer,
                "data": {"channel": "admin", "apiKey": hidden_value},
                "evidence": [
                    {
                        "tool": "inventario",
                        "toolInput": {
                            "authorization": hidden_value,
                            "product": "BICI-1",
                        },
                        "observationPreview": f'{{"password":"{hidden_value}"}}',
                    }
                ],
                "requiresConfirmation": False,
            },
        )

    settings = ClientSettings(
        base_url="http://n8n:5678/webhook/v1/admin",
        service_token=SecretStr(secrets.token_urlsafe(24)),
    )
    with N8nClient(settings, transport=httpx2.MockTransport(respond)) as client:
        result = client.chat(ChatRequest(sessionId="admin-qa", chatInput="Consulta"))

    assert hidden_value not in result.model_dump_json()
    assert result.evidence[0]["tool"] == "inventario"
    assert "BICI-1" in result.model_dump_json()
    assert result.output == answer
