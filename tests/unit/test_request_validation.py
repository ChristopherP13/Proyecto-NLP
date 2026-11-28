import pytest
from app.services.n8n_client import ChatRequest, ReadRequest
from pydantic import ValidationError


def test_read_rejects_blank_session_and_boolean_page() -> None:
    with pytest.raises(ValidationError):
        _ = ReadRequest(sessionId="  ", resource="products", page=1, pageSize=10)
    with pytest.raises(ValidationError):
        _ = ReadRequest(
            sessionId="admin-1", resource="products", page=True, pageSize=10
        )


def test_chat_rejects_whitespace_only_input() -> None:
    with pytest.raises(ValidationError):
        _ = ChatRequest(sessionId="admin-1", chatInput="  ")
