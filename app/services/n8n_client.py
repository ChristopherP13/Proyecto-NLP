"""Typed client for PymePilot's authenticated n8n admin webhooks."""

from __future__ import annotations

import os
import socket
from http import HTTPStatus
from typing import TYPE_CHECKING, Final, Self
from urllib.parse import urlsplit

import httpx2
from app.services.admin_contracts import (
    ChatRequest,
    ChatResponse,
    ClientSettings,
    ErrorData,
    ErrorResponse,
    JsonObject,
    ReadData,
    ReadEvidence,
    ReadRequest,
    ReadResource,
    ReadResponse,
)
from app.services.admin_write import (
    CommitRequest,
    WriteRequest,
    WriteResponse,
    confirmed_commit,
)
from app.services.audit_version import target_version as audit_target_version
from app.services.client_errors import N8nClientError
from app.services.response_security import (
    JSON_VALUE,
    JsonValue,
    contains_credential,
    sanitize_json,
)
from pydantic import BaseModel, SecretStr, ValidationError

if TYPE_CHECKING:
    from types import TracebackType

__all__ = (
    "ChatRequest",
    "ChatResponse",
    "ClientSettings",
    "ErrorData",
    "ErrorResponse",
    "JsonObject",
    "JsonValue",
    "N8nClient",
    "N8nClientError",
    "ReadData",
    "ReadEvidence",
    "ReadRequest",
    "ReadResource",
    "ReadResponse",
)
LIMITS: httpx2.Limits = httpx2.Limits(
    max_connections=200,
    max_keepalive_connections=40,
    keepalive_expiry=30.0,
)
N8N_PORT: Final = 5678
TIMEOUT: httpx2.Timeout = httpx2.Timeout(
    connect=5.0,
    read=30.0,
    write=10.0,
    pool=10.0,
)
SOCKET_OPTIONS: list[tuple[int, int, int]] = [
    (socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
]


class N8nClient:
    """Synchronous HTTP client for authenticated administrative endpoints."""

    _token: str
    _client: httpx2.Client

    def __init__(
        self, settings: ClientSettings, transport: httpx2.BaseTransport | None = None
    ) -> None:
        """Bind a validated internal n8n service and keep its token server-side."""
        address = urlsplit(settings.base_url)
        if (
            address.scheme != "http"
            or address.hostname != "n8n"
            or address.port != N8N_PORT
            or address.path.rstrip("/") != "/webhook/v1/admin"
            or address.query
            or address.fragment
            or not settings.service_token.get_secret_value().strip()
        ):
            raise N8nClientError(
                code="CLIENT_CONFIGURATION_INVALID",
                message="La URL debe apuntar al servicio interno de n8n.",
            )
        self._token = settings.service_token.get_secret_value()
        self._client = httpx2.Client(
            base_url=f"{settings.base_url.rstrip('/')}/",
            headers={"X-Pyme-Token": self._token},
            timeout=TIMEOUT,
            transport=transport
            or httpx2.HTTPTransport(
                http2=True,
                retries=3,
                limits=LIMITS,
                socket_options=SOCKET_OPTIONS,
            ),
            follow_redirects=False,
        )

    @classmethod
    def from_environment(cls) -> Self:
        """Build the client from the Compose-internal URL and service token."""
        base_url = os.environ.get("N8N_ADMIN_BASE_URL", "").strip()
        service_token = os.environ.get("PYME_N8N_SERVICE_TOKEN", "").strip()
        if not base_url or not service_token:
            raise N8nClientError(
                code="CLIENT_CONFIGURATION_MISSING",
                message="Falta configurar la conexión privada con n8n.",
            )
        try:
            settings = ClientSettings(
                base_url=base_url,
                service_token=SecretStr(service_token),
            )
        except ValidationError as error:
            raise N8nClientError(
                code="CLIENT_CONFIGURATION_INVALID",
                message="La dirección privada de n8n no es válida.",
            ) from error
        return cls(settings)

    def read(self, request: ReadRequest) -> ReadResponse:
        """Fetch one allowlisted resource page from n8n."""
        content = self._post("read", request)
        return self._parse(content, ReadResponse)

    def chat(self, request: ChatRequest) -> ChatResponse:
        """Send an administrative chat turn to n8n."""
        content = self._post("chat", request)
        sanitized = sanitize_json(JSON_VALUE.validate_json(content))
        return self._parse(JSON_VALUE.dump_json(sanitized), ChatResponse)

    def preview(self, request: WriteRequest) -> WriteResponse:
        """Request a server-side preview without committing a write."""
        if self.target_version(request) != request.target_version:
            raise N8nClientError(
                code="VERSION_CONFLICT",
                message="La versión cambió. Actualiza el registro antes de continuar.",
            )
        return self._parse(self._post("write", request), WriteResponse)

    def target_version(self, request: WriteRequest) -> int:
        """Count matching applied audit records only after all pages are complete."""
        return audit_target_version(self, request)

    def commit(
        self, request: WriteRequest, preview: WriteResponse, *, confirmed: bool
    ) -> WriteResponse:
        """Commit only the exact operation acknowledged in a preview."""
        commit = confirmed_commit(request, preview, confirmed=confirmed)
        try:
            return self._parse(self._post("write", commit), WriteResponse)
        except N8nClientError as error:
            if (
                error.code in {"N8N_INVALID_RESPONSE", "N8N_UNSAFE_RESPONSE"}
                or (
                    error.status_code is not None
                    and error.status_code >= HTTPStatus.INTERNAL_SERVER_ERROR
                )
                or (
                    error.status_code is not None
                    and HTTPStatus.MULTIPLE_CHOICES
                    <= error.status_code
                    < HTTPStatus.BAD_REQUEST
                )
            ):
                raise N8nClientError(
                    code="WRITE_UNCERTAIN",
                    message="Resultado incierto. Reconcilia antes de reintentar.",
                ) from error
            raise

    def close(self) -> None:
        """Release the pooled HTTP connections."""
        self._client.close()

    def __enter__(self) -> Self:
        """Return this client for a scoped HTTP connection lifetime."""
        return self

    def __exit__(
        self,
        _exc_type: type[BaseException] | None,
        _exc_value: BaseException | None,
        _traceback: TracebackType | None,
    ) -> None:
        """Close pooled connections when the client scope ends."""
        self.close()

    def _post(self, path: str, request: BaseModel) -> bytes:
        try:
            response = self._client.post(
                path,
                json=request.model_dump(mode="json", by_alias=True, exclude_none=True),
            )
        except httpx2.RequestError as error:
            if isinstance(request, CommitRequest):
                raise N8nClientError(
                    code="WRITE_UNCERTAIN",
                    message="Resultado incierto. Reconcilia antes de reintentar.",
                ) from error
            if isinstance(error, httpx2.TimeoutException):
                raise N8nClientError(
                    code="N8N_TIMEOUT",
                    message="n8n no respondió dentro del tiempo permitido.",
                ) from error
            raise N8nClientError(
                code="N8N_UNAVAILABLE",
                message="No se pudo conectar con n8n por la red interna.",
            ) from error

        if not response.is_success:
            try:
                error_response = ErrorResponse.model_validate_json(response.content)
            except ValidationError:
                error_response = ErrorResponse()
            message = error_response.output or "n8n rechazó la solicitud."
            if self._token in message:
                message = "n8n rechazó la solicitud; revisa la configuración."
            code = error_response.data.error_code if error_response.data else None
            code = code or "N8N_HTTP_ERROR"
            if self._token in code:
                code = "N8N_HTTP_ERROR"
            raise N8nClientError(
                code=code,
                message=message,
                status_code=response.status_code,
            )
        try:
            value = JSON_VALUE.validate_json(response.content)
        except ValidationError:
            raise N8nClientError(
                code="N8N_INVALID_RESPONSE",
                message="n8n devolvió una respuesta que no cumple el contrato v1.",
            ) from None
        if contains_credential(value, self._token):
            raise N8nClientError(
                code="N8N_UNSAFE_RESPONSE",
                message="Respuesta bloqueada por contener datos de autenticación.",
            )
        return response.content

    @staticmethod
    def _parse[ResponseModel: BaseModel](
        content: bytes, response_model: type[ResponseModel]
    ) -> ResponseModel:
        try:
            return response_model.model_validate_json(content)
        except ValidationError as error:
            raise N8nClientError(
                code="N8N_INVALID_RESPONSE",
                message="n8n devolvió una respuesta que no cumple el contrato v1.",
            ) from error
