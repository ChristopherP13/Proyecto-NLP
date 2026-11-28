"""Safe errors returned by the administrative HTTP client."""

from dataclasses import dataclass
from typing import override


@dataclass(frozen=True, slots=True)
class N8nClientError(Exception):
    """Safe client-facing failure with no request header or response-body dump."""

    code: str
    message: str
    status_code: int | None = None

    @override
    def __str__(self) -> str:
        return self.message
