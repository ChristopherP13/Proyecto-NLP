"""Compute administrative write versions from complete audit reads."""

from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.admin_contracts import ReadRequest
from app.services.client_errors import N8nClientError
from app.services.read_pages import read_all

if TYPE_CHECKING:
    from app.services.admin_write import WriteRequest
    from app.services.read_pages import ReadClient


def target_version(reader: ReadClient, request: WriteRequest) -> int:
    """Count matching applied records only when all audit pages are complete."""
    try:
        result = read_all(
            reader,
            ReadRequest(
                sessionId=request.admin_session,
                resource="audit",
                page=1,
                pageSize=100,
            ),
        )
    except N8nClientError as error:
        if error.code != "READ_INCOMPLETE":
            raise
        raise N8nClientError(
            code="AUDIT_INCOMPLETE",
            message="Auditoría incompleta; no se puede preparar el cambio.",
        ) from error
    operation_ids: set[str] = set()
    for row in result.items:
        operation_id = row.get("operation_id")
        if (
            not isinstance(operation_id, str)
            or not operation_id
            or operation_id in operation_ids
        ):
            raise N8nClientError(
                code="AUDIT_INCOMPLETE",
                message="Auditoría inconsistente; no se puede continuar.",
            )
        operation_ids.add(operation_id)
    return 1 + sum(
        row.get("operation") == request.action
        and row.get("record_id") == request.target_id
        and row.get("result") == "applied"
        for row in result.items
    )
