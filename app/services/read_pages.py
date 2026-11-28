"""Read every page of an administrative resource without inventing data."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Protocol

from app.services.client_errors import N8nClientError

if TYPE_CHECKING:
    from app.services.admin_contracts import (
        JsonObject,
        ReadEvidence,
        ReadRequest,
        ReadResponse,
    )


class ReadClient(Protocol):
    """Authenticated reader used for a paginated resource."""

    def read(self, request: ReadRequest) -> ReadResponse:
        """Fetch one resource page."""
        ...


@dataclass(frozen=True, slots=True)
class CompleteRead:
    """Rows and source evidence from a complete paginated read."""

    items: tuple[JsonObject, ...]
    evidence: tuple[ReadEvidence, ...]


def read_all(client: ReadClient, request: ReadRequest) -> CompleteRead:
    """Fetch every page or reject a changed or incomplete response."""
    page = 1
    total: int | None = None
    rows: list[JsonObject] = []
    evidence: list[ReadEvidence] = []
    while total is None or len(rows) < total:
        response = client.read(request.model_copy(update={"page": page}))
        data = response.data
        if (
            response.status != "ok"
            or data.resource != request.resource
            or data.page != page
            or data.page_size != request.page_size
            or (total is not None and data.total != total)
            or len(data.items) != min(request.page_size, data.total - len(rows))
        ):
            raise N8nClientError(
                code="READ_INCOMPLETE",
                message="La lectura está incompleta o cambió durante la consulta.",
            )
        total = data.total
        rows.extend(data.items)
        evidence.extend(response.evidence)
        page += 1
    return CompleteRead(items=tuple(rows), evidence=tuple(evidence))
