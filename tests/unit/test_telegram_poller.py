"""Offline unit tests for PymePilot's private outbound Telegram poller."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Final

import httpx2
import pytest
from pydantic import BaseModel, SecretStr, TypeAdapter, ValidationError
from scripts.telegram.poller import (
    ActiveWebhookError,
    CursorStore,
    JsonValue,
    PollerLockError,
    PollerSettings,
    RedactTokenFilter,
    TelegramApiError,
    TelegramPoller,
    configure_logging,
    redact_secret,
)

if TYPE_CHECKING:
    from pathlib import Path

_JSON_OBJECT_ADAPTER: Final = TypeAdapter(dict[str, JsonValue])


class _ForwardedPayload(BaseModel):
    bot_id: str
    update: dict[str, JsonValue]


def _parse_forwarded_uid(raw: bytes) -> tuple[str, int]:
    parsed = _ForwardedPayload.model_validate_json(raw)
    uid = parsed.update["update_id"]
    assert isinstance(uid, int)
    return parsed.bot_id, uid


def _settings(tmp_path: Path, **overrides: object) -> PollerSettings:
    defaults: dict[str, object] = {
        "bot_token": SecretStr("unit-test-tg-token"),
        "internal_token": SecretStr("unit-test-internal-token"),
        "cursor_file": tmp_path / "cursor.json",
    }
    defaults.update(overrides)
    return PollerSettings.model_validate(defaults)


def test_preflight_resolves_bot_id_with_empty_webhook(tmp_path: Path) -> None:
    def tg(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/getMe"):
            return httpx2.Response(
                200,
                json={"ok": True, "result": {"id": 998877, "is_bot": True}},
            )
        if request.url.path.endswith("/getWebhookInfo"):
            return httpx2.Response(
                200,
                json={"ok": True, "result": {"url": "", "pending_update_count": 0}},
            )
        return httpx2.Response(404)

    with TelegramPoller(
        _settings(tmp_path),
        telegram_transport=httpx2.MockTransport(tg),
        n8n_transport=httpx2.MockTransport(lambda _req: httpx2.Response(200)),
    ) as poller:
        assert poller.preflight() == "998877"


def test_preflight_blocks_when_webhook_is_active_by_default(tmp_path: Path) -> None:
    def tg(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/getMe"):
            return httpx2.Response(
                200, json={"ok": True, "result": {"id": 998877, "is_bot": True}}
            )
        return httpx2.Response(
            200,
            json={
                "ok": True,
                "result": {
                    "url": "https://example.invalid/hook",
                    "pending_update_count": 2,
                },
            },
        )

    with (
        TelegramPoller(
            _settings(tmp_path, delete_webhook=False),
            telegram_transport=httpx2.MockTransport(tg),
            n8n_transport=httpx2.MockTransport(lambda _req: httpx2.Response(200)),
        ) as poller,
        pytest.raises(ActiveWebhookError),
    ):
        _ = poller.preflight()


def test_preflight_deletes_webhook_without_dropping_updates_when_enabled(
    tmp_path: Path,
) -> None:
    delete_payloads: list[dict[str, JsonValue]] = []

    def tg(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/getMe"):
            return httpx2.Response(
                200, json={"ok": True, "result": {"id": 998877, "is_bot": True}}
            )
        if request.url.path.endswith("/getWebhookInfo"):
            return httpx2.Response(
                200,
                json={
                    "ok": True,
                    "result": {
                        "url": "https://example.invalid/hook",
                        "pending_update_count": 1,
                    },
                },
            )
        if request.url.path.endswith("/deleteWebhook"):
            delete_payloads.append(_JSON_OBJECT_ADAPTER.validate_json(request.content))
            return httpx2.Response(200, json={"ok": True, "result": True})
        return httpx2.Response(404)

    with TelegramPoller(
        _settings(tmp_path, delete_webhook=True),
        telegram_transport=httpx2.MockTransport(tg),
        n8n_transport=httpx2.MockTransport(lambda _req: httpx2.Response(200)),
    ) as poller:
        assert poller.preflight() == "998877"

    assert delete_payloads == [{"drop_pending_updates": False}]


def test_poll_once_forwards_ordered_updates_and_advances_cursor(
    tmp_path: Path,
) -> None:
    forwarded: list[tuple[str, int]] = []
    seen_headers: list[str] = []

    def tg(request: httpx2.Request) -> httpx2.Response:
        assert request.url.path.endswith("/getUpdates")
        return httpx2.Response(
            200,
            json={
                "ok": True,
                "result": [
                    {"update_id": 12, "callback_query": {"id": "cb-1"}},
                    {"update_id": 10, "message": {"text": "/start"}},
                    {"update_id": 11, "message": {"text": "/nuevo"}},
                ],
            },
        )

    def n8n(request: httpx2.Request) -> httpx2.Response:
        seen_headers.append(request.headers["x-telegram-internal-token"])
        bot_id, uid = _parse_forwarded_uid(request.content)
        forwarded.append((bot_id, uid))
        status = "callback_confirmed" if uid == 12 else "processed"
        return httpx2.Response(200, json={"status": status, "requestId": f"TG-{uid}"})

    with TelegramPoller(
        _settings(tmp_path),
        telegram_transport=httpx2.MockTransport(tg),
        n8n_transport=httpx2.MockTransport(n8n),
    ) as poller:
        result = poller.poll_once("998877")

    assert result.fetched == 3
    assert result.accepted == 3
    assert result.next_offset == 13
    assert result.failed_update_id is None
    assert [uid for _, uid in forwarded] == [10, 11, 12]
    assert all(bot_id == "998877" for bot_id, _ in forwarded)
    assert seen_headers == ["unit-test-internal-token"] * 3
    assert CursorStore(tmp_path / "cursor.json").load_offset("998877") == 13


def test_poll_once_treats_duplicate_and_private_chat_only_as_terminal_acks(
    tmp_path: Path,
) -> None:
    def tg(request: httpx2.Request) -> httpx2.Response:
        _ = request
        return httpx2.Response(
            200,
            json={
                "ok": True,
                "result": [
                    {"update_id": 21, "message": {"text": "/start"}},
                    {"update_id": 22, "message": {"chat": {"type": "group"}}},
                ],
            },
        )

    def n8n(request: httpx2.Request) -> httpx2.Response:
        _, uid = _parse_forwarded_uid(request.content)
        if uid == 21:
            return httpx2.Response(
                200, json={"status": "duplicate_ignored", "requestId": "TG-21"}
            )
        return httpx2.Response(
            403, json={"status": "rejected", "errorCode": "PRIVATE_CHAT_ONLY"}
        )

    with TelegramPoller(
        _settings(tmp_path),
        telegram_transport=httpx2.MockTransport(tg),
        n8n_transport=httpx2.MockTransport(n8n),
    ) as poller:
        result = poller.poll_once("998877")

    assert result.accepted == 1
    assert result.rejected_permanent == 1
    assert result.next_offset == 23
    assert CursorStore(tmp_path / "cursor.json").load_offset("998877") == 23


def test_poll_once_stops_and_preserves_offset_before_failed_update(
    tmp_path: Path,
) -> None:
    def tg(request: httpx2.Request) -> httpx2.Response:
        _ = request
        return httpx2.Response(
            200,
            json={
                "ok": True,
                "result": [
                    {"update_id": 30, "message": {"text": "hola"}},
                    {"update_id": 31, "message": {"text": "cotiza"}},
                    {"update_id": 32, "message": {"text": "gracias"}},
                ],
            },
        )

    def n8n(request: httpx2.Request) -> httpx2.Response:
        _, uid = _parse_forwarded_uid(request.content)
        if uid == 31:
            return httpx2.Response(503, json={"status": "error"})
        return httpx2.Response(200, json={"status": "processed"})

    with TelegramPoller(
        _settings(tmp_path),
        telegram_transport=httpx2.MockTransport(tg),
        n8n_transport=httpx2.MockTransport(n8n),
    ) as poller:
        result = poller.poll_once("998877")

    assert result.accepted == 1
    assert result.next_offset == 31
    assert result.failed_update_id == 31
    assert CursorStore(tmp_path / "cursor.json").load_offset("998877") == 31


def test_crash_resume_reuses_persisted_offset_across_poller_instances(
    tmp_path: Path,
) -> None:
    seen_offsets: list[int | None] = []

    def tg(request: httpx2.Request) -> httpx2.Response:
        payload = _JSON_OBJECT_ADAPTER.validate_json(request.content)
        offset_val = payload.get("offset")
        assert offset_val is None or isinstance(offset_val, int)
        seen_offsets.append(offset_val)
        if offset_val is None:
            return httpx2.Response(
                200, json={"ok": True, "result": [{"update_id": 50}]}
            )
        return httpx2.Response(200, json={"ok": True, "result": []})

    n8n = httpx2.MockTransport(
        lambda _req: httpx2.Response(200, json={"status": "processed"})
    )

    with TelegramPoller(
        _settings(tmp_path),
        telegram_transport=httpx2.MockTransport(tg),
        n8n_transport=n8n,
    ) as first_poller:
        _ = first_poller.poll_once("998877")

    with TelegramPoller(
        _settings(tmp_path),
        telegram_transport=httpx2.MockTransport(tg),
        n8n_transport=n8n,
    ) as restarted_poller:
        _ = restarted_poller.poll_once("998877")

    assert seen_offsets == [None, 51]


def test_secret_redaction_strips_bot_token_from_errors(tmp_path: Path) -> None:
    synthetic_secret = "998877:" + "FakeSecretForRedactionTest"
    scrubbed = redact_secret(
        f"POST https://api.telegram.org/bot{synthetic_secret}/getUpdates failed",
        synthetic_secret,
    )
    assert synthetic_secret not in scrubbed
    assert "[REDACTED]" in scrubbed

    def failing_tg(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(401, request=request)

    with TelegramPoller(
        _settings(tmp_path, bot_token=SecretStr(synthetic_secret)),
        telegram_transport=httpx2.MockTransport(failing_tg),
        n8n_transport=httpx2.MockTransport(lambda _req: httpx2.Response(200)),
    ) as poller:
        with pytest.raises(TelegramApiError) as exc_info:
            _ = poller.preflight()
        assert synthetic_secret not in str(exc_info.value)


def test_logging_filter_redacts_httpx2_urls_and_suppresses_info() -> None:
    configure_logging()
    assert logging.getLogger("httpx2").level >= logging.WARNING
    assert logging.getLogger("httpcore2").level >= logging.WARNING

    synthetic_secret = "998877:" + "FakeSecretForLogFilter"
    record = logging.LogRecord(
        name="httpx2",
        level=logging.WARNING,
        pathname=__file__,
        lineno=1,
        msg="HTTP Request: GET https://api.telegram.org/bot%s/getMe",
        args=(synthetic_secret,),
        exc_info=None,
    )
    assert RedactTokenFilter().filter(record) is True
    assert synthetic_secret not in record.getMessage()
    assert "bot[REDACTED]" in record.getMessage()


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://demo.app.github.dev/webhook/v1/internal/telegram/update",
        "https://evil.example.com/webhook/v1/internal/telegram/update",
        "http://n8n:5678/webhook/v1/admin/chat",
        "http://n8n:5678/webhook/v1/internal/telegram/update?debug=1",
    ],
)
def test_rejects_public_or_non_internal_webhook_urls(
    tmp_path: Path, bad_url: str
) -> None:
    with pytest.raises(ValidationError):
        _ = _settings(tmp_path, n8n_webhook_url=bad_url)


def test_single_instance_lock_prevents_concurrent_poller(tmp_path: Path) -> None:
    cursor_path = tmp_path / "cursor.json"
    first = CursorStore(cursor_path)
    second = CursorStore(cursor_path)
    first.acquire_lock()
    try:
        with pytest.raises(PollerLockError):
            second.acquire_lock()
    finally:
        first.release_lock()
    second.acquire_lock()
    second.release_lock()
