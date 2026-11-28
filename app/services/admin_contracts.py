"""Typed read and chat contracts for the administrative n8n API."""

from __future__ import annotations

from typing import ClassVar, Literal

from app.services.response_security import JsonValue
from pydantic import BaseModel, ConfigDict, Field, SecretStr

type JsonObject = dict[str, JsonValue]
type ReadResource = Literal[
    "products",
    "suppliers",
    "offers",
    "inventory",
    "quotes",
    "quote_details",
    "orders",
    "order_details",
    "order_history",
    "policies",
    "audit",
]


class ClientSettings(BaseModel):
    """Validated internal n8n address and service credential."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)
    base_url: str = Field(min_length=1)
    service_token: SecretStr


class ReadRequest(BaseModel):
    """Versioned CRM read request accepted by the n8n allowlist endpoint."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid", populate_by_name=True
    )
    schema_version: Literal["1.0"] = Field(default="1.0", alias="schemaVersion")
    session_id: str = Field(
        min_length=1, max_length=200, pattern=r"\S", alias="sessionId"
    )
    resource: ReadResource
    page: int = Field(strict=True, ge=1, le=100_000)
    page_size: int = Field(strict=True, ge=1, le=100, alias="pageSize")
    search: str | None = Field(default=None, max_length=200)
    status: str | None = Field(default=None, max_length=200)


class ReadEvidence(BaseModel):
    """Grounding metadata attached to an administrative data response."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")
    source: Literal["business_sheet"]
    sheet: str
    retrieved_at: str = Field(alias="retrievedAt")


class ReadData(BaseModel):
    """Paginated rows returned by the admin read workflow."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")
    resource: ReadResource | None
    page: int | None
    page_size: int | None = Field(alias="pageSize")
    total: int = Field(ge=0)
    items: list[JsonObject]


class ReadResponse(BaseModel):
    """Stable response envelope for CRM data reads."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")
    schema_version: Literal["1.0"] = Field(alias="schemaVersion")
    request_id: str = Field(alias="requestId")
    status: Literal["ok", "invalid_request", "unauthorized", "unavailable"]
    output: str
    data: ReadData
    evidence: list[ReadEvidence]
    requires_confirmation: Literal[False] = Field(alias="requiresConfirmation")


class ChatRequest(BaseModel):
    """Versioned administrative chat request for n8n memory and grounding."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        frozen=True, extra="forbid", populate_by_name=True
    )
    session_id: str = Field(
        min_length=1, max_length=128, pattern=r"\S", alias="sessionId"
    )
    chat_input: str = Field(
        min_length=1, max_length=4000, pattern=r"\S", alias="chatInput"
    )


class ChatResponse(BaseModel):
    """Response envelope for the administrative assistant."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="forbid")
    schema_version: Literal["1.0"] = Field(alias="schemaVersion")
    request_id: str = Field(alias="requestId")
    status: str
    output: str
    data: JsonObject
    evidence: list[JsonObject]
    requires_confirmation: bool = Field(alias="requiresConfirmation")


class ErrorData(BaseModel):
    """Sanitized error details understood by the client."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="allow")
    error_code: str | None = Field(default=None, alias="errorCode")


class ErrorResponse(BaseModel):
    """Sanitized n8n error response subset."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True, extra="allow")
    output: str | None = None
    data: ErrorData | None = None
