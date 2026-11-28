"""Typed administrative write requests and preview responses."""

from __future__ import annotations

from datetime import date
from typing import Annotated, ClassVar, Literal, Self

from app.services.client_errors import N8nClientError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

type Identifier = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]
type Quantity = Annotated[int, Field(strict=True, ge=1, le=1_000_000)]
type Count = Annotated[int, Field(strict=True, ge=0, le=1_000_000)]
type IsoDate = Annotated[str, Field(pattern=r"^[0-9]{4}-[0-9]{2}-[0-9]{2}$")]
type SafeText = Annotated[
    str, Field(min_length=1, max_length=1000, pattern=r"^[^\x00-\x1f]+$")
]


class SupplierPayload(BaseModel):
    """Supplier fields accepted by the administrative workflow."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    nombre: SafeText
    status: Literal["active", "inactive"]
    pais: Annotated[str, Field(pattern=r"^[A-Z]{2}$")] | None = None
    currency_code: Literal["COP", "USD"] | None = None
    contacto: SafeText | None = None

    @field_validator("nombre", "contacto")
    @classmethod
    def nonblank_text(cls, value: str | None) -> str | None:
        """Reject whitespace-only values without changing the supplied text."""
        if value is not None and not value.strip():
            code = "blank_text"
            raise PydanticCustomError(code, "El texto no puede estar vacío.")
        return value


class OfferPayload(BaseModel):
    """Offer fields accepted by the administrative workflow."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    supplier_id: Identifier
    product_id: Identifier
    unit_cost: Annotated[str, Field(pattern=r"^[0-9]{1,15}(?:\.[0-9]{1,8})?$")]
    source_currency: Literal["COP", "USD"]
    offer_status: Literal["active", "inactive"]
    min_qty: Quantity
    valid_from: IsoDate
    valid_to: IsoDate
    max_qty: Quantity | None = None
    lead_days: Count | None = None
    warranty_months: Count | None = None
    availability: Count | None = None

    @field_validator("valid_from", "valid_to")
    @classmethod
    def calendar_date(cls, value: str) -> str:
        """Require a real calendar date in the workflow's ISO format."""
        _ = date.fromisoformat(value)
        return value

    @model_validator(mode="after")
    def consistent_limits(self) -> Self:
        """Reject inverted validity periods and quantity ranges."""
        if self.valid_from > self.valid_to or (
            self.max_qty is not None and self.max_qty < self.min_qty
        ):
            code = "invalid_range"
            raise PydanticCustomError(code, "Los límites no son válidos.")
        return self


class OrderStatusPayload(BaseModel):
    """Previous and requested order states."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    previous_status: Identifier
    new_status: Identifier

    @model_validator(mode="after")
    def valid_transition(self) -> Self:
        """Enforce the workflow's allowed order transitions."""
        transitions = {
            "confirmed": ("preparing", "awaiting_supply", "cancelled"),
            "preparing": ("awaiting_supply", "ready_to_ship", "cancelled"),
            "awaiting_supply": ("preparing", "cancelled"),
            "ready_to_ship": ("shipped", "cancelled"),
            "shipped": ("delivered",),
        }
        if self.new_status not in transitions.get(self.previous_status, ()):
            code = "invalid_transition"
            raise PydanticCustomError(code, "Transición no permitida.")
        return self


class WriteRequest(BaseModel):
    """A preview request bound to an action, target, and version."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    mode: Literal["preview"] = "preview"
    admin_session: Identifier
    action: Literal["update_order_status", "upsert_supplier", "upsert_offer"]
    target_id: Identifier
    target_version: Quantity
    payload: SupplierPayload | OfferPayload | OrderStatusPayload

    @model_validator(mode="after")
    def validate_action_payload(self) -> Self:
        """Bind each action to its own allowlisted payload fields."""
        action = self.action
        payload = self.payload
        valid = (
            (
                action == "update_order_status"
                and isinstance(payload, OrderStatusPayload)
            )
            or (action == "upsert_supplier" and isinstance(payload, SupplierPayload))
            or (action == "upsert_offer" and isinstance(payload, OfferPayload))
        )
        if not valid:
            code = "action_payload_mismatch"
            raise PydanticCustomError(
                code,
                "Los campos no corresponden a la acción solicitada.",
            )
        return self


class CommitRequest(BaseModel):
    """A confirmed request bound to the exact previewed parameters."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    mode: Literal["commit"] = "commit"
    admin_session: str
    action: Literal["update_order_status", "upsert_supplier", "upsert_offer"]
    target_id: str
    target_version: int
    payload: SupplierPayload | OfferPayload | OrderStatusPayload
    preview_id: str = Field(min_length=1)
    confirmed: Literal[True]


class WriteResponse(BaseModel):
    """Administrative write response with server-issued preview data."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)
    schema_version: Literal["1.0"] = Field(alias="schemaVersion")
    request_id: str = Field(alias="requestId")
    status: str
    output: str
    data: dict[str, str | int | float | bool | dict[str, str | int | None] | None]
    evidence: list[dict[str, str]]
    requires_confirmation: bool = Field(alias="requiresConfirmation")


def confirmed_commit(
    request: WriteRequest, preview: WriteResponse, *, confirmed: bool
) -> CommitRequest:
    """Build a commit only for the exact operation explicitly confirmed."""
    preview_id = preview.data.get("previewId")
    if (
        confirmed is not True
        or preview.status != "proposal_ready"
        or not preview.requires_confirmation
        or not isinstance(preview_id, str)
        or not preview_id
        or preview.data.get("action") != request.action
        or preview.data.get("targetId") != request.target_id
        or preview.data.get("targetVersion") != request.target_version
        or preview.data.get("payload")
        != request.payload.model_dump(mode="json", exclude_none=True)
    ):
        raise N8nClientError(
            code="CONFIRMATION_REQUIRED",
            message="Se necesita una vista previa y confirmación explícita.",
        )
    return CommitRequest(
        admin_session=request.admin_session,
        action=request.action,
        target_id=request.target_id,
        target_version=request.target_version,
        payload=request.payload,
        preview_id=preview_id,
        confirmed=True,
    )
