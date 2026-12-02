#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "fpdf2==2.9.0",
#     "httpx2[http2,brotli,zstd]==2.16.2",
#     "pydantic>=2.12,<3",
# ]
# ///

# --- How to run ---
# 1. Bootstrap project uv: bash scripts/setup/bootstrap_uv.sh
# 2. Configure TELEGRAM_BOT_TOKEN and TELEGRAM_INTERNAL_TOKEN in local .env
# 3. Verify bot/webhook state without polling:
#      ./.tools/uv run python scripts/telegram/poller.py --check-only
# 4. Run one cycle or continuous polling:
#      ./.tools/uv run python scripts/telegram/poller.py [--once] [--delete-webhook]
# ------------------

"""Private outbound Telegram long-polling forwarder to n8n internal ingress."""

from __future__ import annotations

import argparse
import fcntl
import logging
import os
import re
import signal
import socket
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, ClassVar, Final, Self, override
from urllib.parse import urlsplit

import httpx2
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationError,
    field_validator,
)

REPO_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.services.reports import customer_quote_pdf  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import FrameType, TracebackType

type JsonValue = (
    str | int | float | bool | list[JsonValue] | dict[str, JsonValue] | None
)

DEFAULT_N8N_WEBHOOK_URL: Final = "http://n8n:5678/webhook/v1/internal/telegram/update"
DEFAULT_TELEGRAM_API_BASE: Final = "https://api.telegram.org"
DEFAULT_CURSOR_FILE: Final = Path(".pymepilot_telegram_cursor.json")
ALLOWED_UPDATES: Final[tuple[str, ...]] = ("message", "callback_query")
ALLOWED_N8N_HOSTS: Final[frozenset[str]] = frozenset({"n8n", "127.0.0.1", "localhost"})
EXPECTED_N8N_PATH: Final = "/webhook/v1/internal/telegram/update"
ACCEPTED_N8N_STATUSES: Final[frozenset[str]] = frozenset(
    {
        "processed",
        "duplicate_ignored",
        "session_rotated",
        "callback_rejected",
        "callback_confirmed",
        "callback_unconfirmed",
    }
)
LIMITS: httpx2.Limits = httpx2.Limits(
    max_connections=200,
    max_keepalive_connections=40,
    keepalive_expiry=30.0,
)
SOCKET_OPTIONS: list[tuple[int, int, int]] = [
    (socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
]
_BOT_PATH_TOKEN_RE: Final = re.compile(r"/bot[^/\s]+")
_RAW_BOT_TOKEN_RE: Final = re.compile(r"bot\d+:[A-Za-z0-9_-]+")
_SAFE_PDF_FILENAME_RE: Final = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}\.[Pp][Dd][Ff]$"
)
_FILE_MODE: Final = 0o600
_DIR_MODE: Final = 0o700
LOGGER: Final = logging.getLogger("pymepilot.telegram_poller")


class PollerError(Exception):
    """Base exception raised for recoverable or configuration poller errors."""


@dataclass(frozen=True, slots=True)
class PollerConfigurationError(PollerError):
    """Raised when required tokens or private network URLs fail validation."""

    detail: str

    @override
    def __str__(self) -> str:
        return self.detail


@dataclass(frozen=True, slots=True)
class PollerLockError(PollerError):
    """Raised when another poller instance already owns the cursor lock."""

    detail: str

    @override
    def __str__(self) -> str:
        return self.detail


@dataclass(frozen=True, slots=True)
class ActiveWebhookError(PollerError):
    """Raised when Telegram Bot API still has an active webhook URL configured."""

    detail: str

    @override
    def __str__(self) -> str:
        return self.detail


@dataclass(frozen=True, slots=True)
class TelegramApiError(PollerError):
    """Raised when Telegram Bot API returns an HTTP or API-level failure."""

    method: str
    detail: str

    @override
    def __str__(self) -> str:
        return f"Telegram {self.method}: {self.detail}"


def redact_secret(text: str, token: str = "") -> str:
    """Scrub Telegram bot tokens from URLs, errors, and diagnostic strings."""
    cleaned = text
    if token:
        cleaned = cleaned.replace(token, "[REDACTED]")
    cleaned = _RAW_BOT_TOKEN_RE.sub("bot[REDACTED]", cleaned)
    return _BOT_PATH_TOKEN_RE.sub("/bot[REDACTED]", cleaned)


class PollerSettings(BaseModel):
    """Validated runtime configuration for private Telegram long polling."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    bot_token: SecretStr
    internal_token: SecretStr
    n8n_webhook_url: str = DEFAULT_N8N_WEBHOOK_URL
    telegram_api_base: str = DEFAULT_TELEGRAM_API_BASE
    cursor_file: Path = DEFAULT_CURSOR_FILE
    poll_timeout_seconds: Annotated[int, Field(ge=1, le=50)] = 25
    poll_limit: Annotated[int, Field(ge=1, le=100)] = 100
    bot_id_override: str | None = None
    delete_webhook: bool = False
    max_backoff_seconds: Annotated[float, Field(ge=0.0, le=300.0)] = 30.0

    @field_validator("bot_token", "internal_token")
    @classmethod
    def require_nonblank_secret(cls, value: SecretStr) -> SecretStr:
        """Reject blank bot or internal webhook tokens."""
        if not value.get_secret_value().strip():
            msg = "Los tokens de Telegram e ingreso interno son obligatorios."
            raise ValueError(msg)
        return value

    @field_validator("n8n_webhook_url")
    @classmethod
    def require_private_n8n_url(cls, value: str) -> str:
        """Restrict forwarding strictly to the private n8n internal webhook."""
        parsed = urlsplit(value.strip())
        if (
            parsed.scheme != "http"
            or parsed.hostname not in ALLOWED_N8N_HOSTS
            or parsed.path.rstrip("/") != EXPECTED_N8N_PATH
            or parsed.query
            or parsed.fragment
        ):
            msg = (
                "La URL del webhook de n8n debe apuntar por HTTP privado a "
                "/webhook/v1/internal/telegram/update en n8n o localhost."
            )
            raise ValueError(msg)
        return value.strip().rstrip("/")

    @field_validator("telegram_api_base")
    @classmethod
    def validate_telegram_api_base(cls, value: str) -> str:
        """Accept clean Telegram Bot API base URLs without embedded tokens."""
        cleaned = value.strip().rstrip("/")
        parsed = urlsplit(cleaned)
        if (
            parsed.scheme not in {"http", "https"}
            or not parsed.netloc
            or parsed.query
            or parsed.fragment
            or "/bot" in parsed.path
        ):
            msg = "Base URL de Telegram Bot API inválida."
            raise ValueError(msg)
        return cleaned

    @classmethod
    def from_environment(
        cls,
        *,
        cursor_file: Path | None = None,
        poll_timeout_seconds: int = 25,
        poll_limit: int = 100,
        delete_webhook: bool = False,
    ) -> Self:
        """Load validated poller configuration from environment variables."""
        bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        internal_token = os.environ.get("TELEGRAM_INTERNAL_TOKEN", "").strip()
        n8n_url = (
            os.environ.get("N8N_TELEGRAM_WEBHOOK_URL", DEFAULT_N8N_WEBHOOK_URL).strip()
            or DEFAULT_N8N_WEBHOOK_URL
        )
        api_base = (
            os.environ.get("TELEGRAM_API_BASE", DEFAULT_TELEGRAM_API_BASE).strip()
            or DEFAULT_TELEGRAM_API_BASE
        )
        raw_cursor = os.environ.get("TELEGRAM_CURSOR_FILE", "").strip() or str(
            DEFAULT_CURSOR_FILE
        )
        try:
            return cls(
                bot_token=SecretStr(bot_token),
                internal_token=SecretStr(internal_token),
                n8n_webhook_url=n8n_url,
                telegram_api_base=api_base,
                cursor_file=cursor_file or Path(raw_cursor),
                poll_timeout_seconds=poll_timeout_seconds,
                poll_limit=poll_limit,
                delete_webhook=delete_webhook,
            )
        except ValidationError as error:
            raise PollerConfigurationError(redact_secret(str(error), bot_token)) from (
                error
            )


class TelegramBotUser(BaseModel):
    """Minimal subset of `getMe` result."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    id: int
    is_bot: bool = True
    username: str | None = None


class TelegramGetMeResponse(BaseModel):
    """Response envelope returned by Telegram `getMe`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    ok: bool
    result: TelegramBotUser | None = None
    description: str | None = None


class TelegramWebhookInfo(BaseModel):
    """Minimal subset of `getWebhookInfo` result."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    url: str = ""
    pending_update_count: int = 0


class TelegramWebhookInfoResponse(BaseModel):
    """Response envelope returned by Telegram `getWebhookInfo`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    ok: bool
    result: TelegramWebhookInfo | None = None
    description: str | None = None


class TelegramDeleteWebhookResponse(BaseModel):
    """Response envelope returned by Telegram `deleteWebhook`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    ok: bool
    result: bool | None = None
    description: str | None = None


class TelegramGetUpdatesResponse(BaseModel):
    """Response envelope returned by Telegram `getUpdates`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    ok: bool
    result: list[dict[str, JsonValue]] = Field(default_factory=list)
    description: str | None = None


class TelegramSendDocumentResponse(BaseModel):
    """Response envelope returned by Telegram `sendDocument`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="allow", frozen=True)

    ok: bool
    description: str | None = None


def _require_nonblank_text(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        msg = "El campo textual es obligatorio."
        raise ValueError(msg)
    return cleaned


def _optional_clean_text(value: str | None) -> str | None:
    if value is None:
        return None
    cleaned = value.strip()
    return cleaned or None


def _require_nonnegative_decimal_text(value: str) -> str:
    cleaned = _require_nonblank_text(value)
    try:
        parsed = Decimal(cleaned)
    except InvalidOperation as error:
        msg = "El valor monetario debe ser un decimal válido."
        raise ValueError(msg) from error
    if not parsed.is_finite() or parsed < Decimal(0):
        msg = "El valor monetario debe ser finito y no negativo."
        raise ValueError(msg)
    return cleaned


class PublicQuotePdfHeader(BaseModel):
    """Strictly allowlisted public quote header for customer PDF rendering."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    quote_id: str = Field(min_length=1)
    status: str = Field(min_length=1)
    created_at: str | None = None
    business_date: str | None = None
    valid_until: str | None = None
    currency_code: str = Field(min_length=1)
    sale_total: str = Field(min_length=1)
    tax_treatment: str | None = None
    public_terms: str | None = None
    estimated_delivery: str | None = None
    source: str | None = None

    @field_validator("quote_id", "status", "currency_code")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        """Require non-blank header identifiers and labels."""
        return _require_nonblank_text(value)

    @field_validator("sale_total")
    @classmethod
    def validate_sale_total(cls, value: str) -> str:
        """Require a finite non-negative Decimal representation for sale_total."""
        return _require_nonnegative_decimal_text(value)

    @field_validator(
        "created_at",
        "business_date",
        "valid_until",
        "tax_treatment",
        "public_terms",
        "estimated_delivery",
        "source",
    )
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        """Normalize blank optional header fields to None."""
        return _optional_clean_text(value)

    def to_report_payload(self) -> dict[str, str | None]:
        """Project strictly public header fields for `customer_quote_pdf`."""
        return {
            "quote_id": self.quote_id,
            "status": self.status,
            "created_at": self.created_at,
            "business_date": self.business_date,
            "valid_until": self.valid_until,
            "currency_code": self.currency_code,
            "sale_total": self.sale_total,
            "tax_treatment": self.tax_treatment,
            "public_terms": self.public_terms,
            "estimated_delivery": self.estimated_delivery,
            "source": self.source,
        }


class PublicQuotePdfLine(BaseModel):
    """Strictly allowlisted public quote line for customer PDF rendering."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    product_id: str = Field(min_length=1)
    product_name: str = Field(min_length=1)
    quantity: Annotated[int, Field(strict=True, gt=0)]
    sale_unit_price: str = Field(min_length=1)
    sale_currency: str = Field(min_length=1)
    subtotal: str = Field(min_length=1)
    lead_days: Annotated[int, Field(strict=True, ge=0)]
    source: str | None = None

    @field_validator("product_id", "product_name", "sale_currency")
    @classmethod
    def validate_required_text(cls, value: str) -> str:
        """Require non-blank public line fields."""
        return _require_nonblank_text(value)

    @field_validator("sale_unit_price", "subtotal")
    @classmethod
    def validate_money_text(cls, value: str) -> str:
        """Require finite non-negative Decimal strings for line prices."""
        return _require_nonnegative_decimal_text(value)

    @field_validator("source")
    @classmethod
    def normalize_source(cls, value: str | None) -> str | None:
        """Normalize blank line source to None."""
        return _optional_clean_text(value)

    def to_report_payload(self) -> dict[str, str | int | None]:
        """Project strictly public line fields for `customer_quote_pdf`."""
        return {
            "product_id": self.product_id,
            "product_name": self.product_name,
            "quantity": self.quantity,
            "sale_unit_price": self.sale_unit_price,
            "sale_currency": self.sale_currency,
            "subtotal": self.subtotal,
            "lead_days": self.lead_days,
            "source": self.source,
        }


class TelegramPublicQuoteDocument(BaseModel):
    """Validated public PDF delivery instruction returned by n8n."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    chat_id: str = Field(min_length=1)
    filename: str = Field(min_length=5, max_length=124)
    caption: str | None = Field(default=None, max_length=1024)
    quote: PublicQuotePdfHeader
    lines: list[PublicQuotePdfLine] = Field(min_length=1)

    @field_validator("chat_id")
    @classmethod
    def validate_chat_id(cls, value: str) -> str:
        """Require non-blank target chat_id."""
        return _require_nonblank_text(value)

    @field_validator("filename")
    @classmethod
    def sanitize_pdf_filename(cls, value: str) -> str:
        """Enforce a safe basename ending in `.pdf` without path traversal."""
        cleaned = _require_nonblank_text(value)
        if ".." in cleaned or not _SAFE_PDF_FILENAME_RE.fullmatch(cleaned):
            msg = "Nombre de archivo PDF inválido."
            raise ValueError(msg)
        return f"{cleaned[:-4]}.pdf"

    @field_validator("caption")
    @classmethod
    def normalize_caption(cls, value: str | None) -> str | None:
        """Normalize blank optional caption to None."""
        return _optional_clean_text(value)


def render_public_quote_pdf(document: TelegramPublicQuoteDocument) -> bytes:
    """Render a strictly allowlisted customer quotation PDF from validated data."""
    quote_payload = document.quote.to_report_payload()
    line_payloads = [line.to_report_payload() for line in document.lines]
    return customer_quote_pdf(quote_payload, line_payloads)


class N8nIngressResponse(BaseModel):
    """Response contract returned by `/webhook/v1/internal/telegram/update`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(
        extra="allow", frozen=True, populate_by_name=True
    )

    status: str | None = None
    request_id: str | None = Field(default=None, alias="requestId")
    error_code: str | None = Field(default=None, alias="errorCode")
    message: str | None = None
    public_quote_pdf: dict[str, JsonValue] | None = None


class CursorRecord(BaseModel):
    """Durable cursor persisted locally between polling runs."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    bot_id: str = Field(min_length=1)
    offset: Annotated[int, Field(ge=0)]
    updated_at: str = Field(min_length=1)


class PollCycleResult(BaseModel):
    """Non-PII technical outcome of one polling cycle."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    fetched: int
    accepted: int
    rejected_permanent: int
    next_offset: int | None
    failed_update_id: int | None = None
    error: str | None = None


def _extract_update_id(update: dict[str, JsonValue]) -> int | None:
    raw_id = update.get("update_id")
    if isinstance(raw_id, bool) or not isinstance(raw_id, int):
        return None
    return raw_id


def _extract_chat_id_from_message(message: JsonValue) -> str | None:
    if not isinstance(message, dict):
        return None
    chat = message.get("chat")
    if not isinstance(chat, dict):
        return None
    chat_type = chat.get("type")
    if chat_type is not None and chat_type != "private":
        return None
    raw_id = chat.get("id")
    if isinstance(raw_id, int) and not isinstance(raw_id, bool):
        return str(raw_id)
    if isinstance(raw_id, str) and raw_id.strip():
        return raw_id.strip()
    return None


def _extract_incoming_chat_id(update: dict[str, JsonValue]) -> str | None:
    message_chat_id = _extract_chat_id_from_message(update.get("message"))
    if message_chat_id is not None:
        return message_chat_id
    callback_query = update.get("callback_query")
    if isinstance(callback_query, dict):
        return _extract_chat_id_from_message(callback_query.get("message"))
    return None


class CursorStore:
    """Atomic 0o600 cursor file persistence guarded by an exclusive flock."""

    _cursor_file: Path
    _lock_file: Path
    _lock_fd: int | None

    def __init__(self, cursor_file: Path) -> None:
        """Bind cursor storage and its companion `.lock` file path."""
        self._cursor_file = cursor_file
        self._lock_file = cursor_file.with_name(f"{cursor_file.name}.lock")
        self._lock_fd = None

    def acquire_lock(self) -> None:
        """Acquire a non-blocking exclusive instance lock or raise PollerLockError."""
        if self._lock_fd is not None:
            return
        self._lock_file.parent.mkdir(parents=True, exist_ok=True, mode=_DIR_MODE)
        fd = os.open(self._lock_file, os.O_CREAT | os.O_RDWR, _FILE_MODE)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            os.close(fd)
            msg = (
                f"Ya existe otra instancia del poller ejecutándose ({self._lock_file})."
            )
            raise PollerLockError(msg) from error
        self._lock_fd = fd

    def release_lock(self) -> None:
        """Release the exclusive lock file descriptor if held."""
        if self._lock_fd is None:
            return
        try:
            fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
        finally:
            os.close(self._lock_fd)
            self._lock_fd = None

    def load_offset(self, bot_id: str) -> int | None:
        """Return persisted next offset if present and matching `bot_id`."""
        if not self._cursor_file.is_file():
            return None
        try:
            record = CursorRecord.model_validate_json(
                self._cursor_file.read_text(encoding="utf-8")
            )
        except OSError, ValidationError:
            return None
        return record.offset if record.bot_id == bot_id else None

    def save_offset(self, bot_id: str, offset: int) -> None:
        """Atomically persist next Telegram offset with `0o600` permissions."""
        self._cursor_file.parent.mkdir(parents=True, exist_ok=True, mode=_DIR_MODE)
        payload = CursorRecord(
            bot_id=bot_id,
            offset=offset,
            updated_at=datetime.now(UTC).isoformat(),
        ).model_dump_json(indent=2)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self._cursor_file.parent,
            prefix=f".{self._cursor_file.name}.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            _ = handle.write(f"{payload}\n")
        try:
            tmp_path.chmod(_FILE_MODE)
            _ = tmp_path.replace(self._cursor_file)
        except BaseException:
            tmp_path.unlink(missing_ok=True)
            raise


class TelegramPoller:
    """Long-polling forwarder from Telegram Bot API to n8n private ingress."""

    _settings: PollerSettings
    _cursor_store: CursorStore
    _telegram_client: httpx2.Client
    _n8n_client: httpx2.Client

    def __init__(
        self,
        settings: PollerSettings,
        *,
        cursor_store: CursorStore | None = None,
        telegram_transport: httpx2.BaseTransport | None = None,
        n8n_transport: httpx2.BaseTransport | None = None,
    ) -> None:
        """Initialize HTTP clients and cursor storage without opening sockets."""
        self._settings = settings
        self._cursor_store = (
            cursor_store
            if cursor_store is not None
            else CursorStore(settings.cursor_file)
        )
        tg_transport = (
            telegram_transport
            if telegram_transport is not None
            else httpx2.HTTPTransport(
                http2=True,
                retries=3,
                limits=LIMITS,
                socket_options=SOCKET_OPTIONS,
            )
        )
        internal_transport = (
            n8n_transport
            if n8n_transport is not None
            else httpx2.HTTPTransport(
                http2=True,
                retries=3,
                limits=LIMITS,
                socket_options=SOCKET_OPTIONS,
            )
        )
        tg_read_timeout = max(35.0, float(settings.poll_timeout_seconds + 10))
        self._telegram_client = httpx2.Client(
            transport=tg_transport,
            timeout=httpx2.Timeout(
                connect=5.0, read=tg_read_timeout, write=10.0, pool=10.0
            ),
            follow_redirects=False,
        )
        self._n8n_client = httpx2.Client(
            transport=internal_transport,
            timeout=httpx2.Timeout(connect=5.0, read=60.0, write=10.0, pool=10.0),
            follow_redirects=False,
        )

    def close(self) -> None:
        """Close HTTP pools and release any held instance lock."""
        try:
            self._telegram_client.close()
        finally:
            try:
                self._n8n_client.close()
            finally:
                self._cursor_store.release_lock()

    def __enter__(self) -> Self:
        """Enter context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Release clients and locks on context exit."""
        self.close()

    def _bot_method_url(self, method: str) -> str:
        token = self._settings.bot_token.get_secret_value().strip()
        return f"{self._settings.telegram_api_base}/bot{token}/{method}"

    def _call_telegram(
        self, method: str, payload: dict[str, JsonValue] | None = None
    ) -> bytes:
        token = self._settings.bot_token.get_secret_value().strip()
        try:
            if payload is None:
                response = self._telegram_client.get(self._bot_method_url(method))
            else:
                response = self._telegram_client.post(
                    self._bot_method_url(method), json=payload
                )
            _ = response.raise_for_status()
        except httpx2.HTTPError as error:
            detail = redact_secret(str(error), token)
            raise TelegramApiError(
                method, f"{type(error).__name__}: {detail}"
            ) from error
        return response.content

    def _parse_telegram_model[T: BaseModel](
        self, method: str, model: type[T], raw: bytes
    ) -> T:
        try:
            return model.model_validate_json(raw)
        except ValidationError as error:
            raise TelegramApiError(
                method, f"respuesta inválida ({error.error_count()} error/es)"
            ) from error

    def preflight(self) -> str:
        """Verify bot identity via `getMe` and enforce webhook exclusivity."""
        token = self._settings.bot_token.get_secret_value().strip()
        me = self._parse_telegram_model(
            "getMe", TelegramGetMeResponse, self._call_telegram("getMe")
        )
        if not me.ok or me.result is None or not me.result.is_bot:
            method_name = "getMe"
            reason = redact_secret(me.description or "bot inválido", token)
            raise TelegramApiError(method_name, reason)
        bot_id = self._settings.bot_id_override or str(me.result.id)

        info = self._parse_telegram_model(
            "getWebhookInfo",
            TelegramWebhookInfoResponse,
            self._call_telegram("getWebhookInfo"),
        )
        if not info.ok or info.result is None:
            method_name = "getWebhookInfo"
            detail = "ok=false"
            raise TelegramApiError(method_name, detail)

        if info.result.url.strip():
            if not self._settings.delete_webhook:
                msg = (
                    "El bot ya tiene un webhook activo; webhook y getUpdates son "
                    "mutuamente excluyentes. Ejecuta con --delete-webhook si deseas "
                    "cambiar a polling sin descartar updates."
                )
                raise ActiveWebhookError(msg)
            deleted = self._parse_telegram_model(
                "deleteWebhook",
                TelegramDeleteWebhookResponse,
                self._call_telegram("deleteWebhook", {"drop_pending_updates": False}),
            )
            if not deleted.ok or not deleted.result:
                method_name = "deleteWebhook"
                detail = "no se desactivó el webhook"
                raise TelegramApiError(method_name, detail)

        return bot_id

    def send_public_document(
        self, document: TelegramPublicQuoteDocument, pdf_bytes: bytes
    ) -> None:
        """Send a rendered public quotation PDF via Telegram `sendDocument`."""
        token = self._settings.bot_token.get_secret_value().strip()
        data: dict[str, str] = {"chat_id": document.chat_id}
        if document.caption is not None:
            data["caption"] = document.caption
        try:
            response = self._telegram_client.post(
                self._bot_method_url("sendDocument"),
                data=data,
                files={"document": (document.filename, pdf_bytes, "application/pdf")},
            )
            _ = response.raise_for_status()
        except httpx2.HTTPError as error:
            method_name = "sendDocument"
            detail = redact_secret(str(error), token)
            raise TelegramApiError(
                method_name, f"{type(error).__name__}: {detail}"
            ) from error
        parsed = self._parse_telegram_model(
            "sendDocument", TelegramSendDocumentResponse, response.content
        )
        if not parsed.ok:
            method_name = "sendDocument"
            reason = redact_secret(parsed.description or "ok=false", token)
            raise TelegramApiError(method_name, reason)

    def _deliver_public_quote_pdf(
        self,
        update: dict[str, JsonValue],
        raw_pdf_payload: dict[str, JsonValue],
    ) -> None:
        token = self._settings.bot_token.get_secret_value().strip()
        try:
            document = TelegramPublicQuoteDocument.model_validate(raw_pdf_payload)
        except ValidationError as error:
            parts: list[str] = []
            for item in error.errors(include_input=False):
                loc = ".".join(str(part) for part in item["loc"]) or "<root>"
                parts.append(f"{loc}:{item['type']}")
            summary = ", ".join(parts)
            LOGGER.warning(
                "Payload public_quote_pdf rechazado por validación (%d error/es): %s",
                error.error_count(),
                redact_secret(summary, token),
            )
            return

        incoming_chat_id = _extract_incoming_chat_id(update)
        if incoming_chat_id is None or document.chat_id != incoming_chat_id:
            LOGGER.warning(
                "Rechazado envío de PDF público por chat_id inconsistente o ausente."
            )
            return

        pdf_bytes = render_public_quote_pdf(document)
        try:
            self.send_public_document(document, pdf_bytes)
        except TelegramApiError as error:
            LOGGER.warning(
                "Fallo entregando PDF público por sendDocument: %s",
                redact_secret(str(error), token),
            )

    def _forward_update(
        self, bot_id: str, update: dict[str, JsonValue]
    ) -> tuple[bool, bool, str | None]:
        """Forward one update to n8n.

        Returns `(advance_offset, is_permanent_rejection, redacted_error)`.
        """
        headers = {
            "X-Telegram-Internal-Token": (
                self._settings.internal_token.get_secret_value().strip()
            ),
            "Content-Type": "application/json",
        }
        try:
            response = self._n8n_client.post(
                self._settings.n8n_webhook_url,
                headers=headers,
                json={"bot_id": bot_id, "update": update},
            )
        except httpx2.HTTPError as error:
            return (
                False,
                False,
                f"Fallo de transporte hacia n8n ({type(error).__name__})",
            )

        try:
            parsed = N8nIngressResponse.model_validate_json(response.content)
        except ValidationError:
            parsed = N8nIngressResponse()

        if (
            response.status_code == HTTPStatus.OK
            and parsed.status in ACCEPTED_N8N_STATUSES
        ):
            if parsed.public_quote_pdf is not None:
                self._deliver_public_quote_pdf(update, parsed.public_quote_pdf)
            return (True, False, None)
        if (
            response.status_code == HTTPStatus.FORBIDDEN
            and parsed.error_code == "PRIVATE_CHAT_ONLY"
        ):
            return (True, True, None)
        return (
            False,
            False,
            f"n8n rechazó temporalmente update con HTTP {response.status_code}",
        )

    def poll_once(self, bot_id: str) -> PollCycleResult:
        """Fetch one long-poll batch and advance cursor only across acked updates."""
        current_offset = self._cursor_store.load_offset(bot_id)
        payload: dict[str, JsonValue] = {
            "timeout": self._settings.poll_timeout_seconds,
            "limit": self._settings.poll_limit,
            "allowed_updates": list(ALLOWED_UPDATES),
        }
        if current_offset is not None:
            payload["offset"] = current_offset

        envelope = self._parse_telegram_model(
            "getUpdates",
            TelegramGetUpdatesResponse,
            self._call_telegram("getUpdates", payload),
        )
        if not envelope.ok:
            method_name = "getUpdates"
            reason = redact_secret(
                envelope.description or "ok=false",
                self._settings.bot_token.get_secret_value().strip(),
            )
            raise TelegramApiError(method_name, reason)

        ordered: list[tuple[int, dict[str, JsonValue]]] = []
        for item in envelope.result:
            uid = _extract_update_id(item)
            if uid is not None:
                ordered.append((uid, item))
        ordered.sort(key=lambda pair: pair[0])

        accepted = 0
        rejected_permanent = 0
        next_offset = current_offset

        for update_id, update in ordered:
            advance, is_perm_reject, error_msg = self._forward_update(bot_id, update)
            if not advance:
                return PollCycleResult(
                    fetched=len(ordered),
                    accepted=accepted,
                    rejected_permanent=rejected_permanent,
                    next_offset=next_offset,
                    failed_update_id=update_id,
                    error=error_msg,
                )
            if is_perm_reject:
                rejected_permanent += 1
            else:
                accepted += 1
            next_offset = update_id + 1
            self._cursor_store.save_offset(bot_id, next_offset)

        return PollCycleResult(
            fetched=len(ordered),
            accepted=accepted,
            rejected_permanent=rejected_permanent,
            next_offset=next_offset,
        )

    def run_once(self) -> PollCycleResult:
        """Acquire exclusive lock, run preflight checks, and execute one poll cycle."""
        self._cursor_store.acquire_lock()
        bot_id = self.preflight()
        return self.poll_once(bot_id)

    def run_forever(
        self,
        *,
        sleep_fn: Callable[[float], None] = time.sleep,
        max_cycles: int | None = None,
    ) -> int:
        """Run long polling continuously until interrupted or `max_cycles` reached."""
        stop_requested = False

        def _handle_stop(signum: int, frame: FrameType | None) -> None:
            nonlocal stop_requested
            _ = (signum, frame)
            stop_requested = True

        prev_int = signal.getsignal(signal.SIGINT)
        prev_term = signal.getsignal(signal.SIGTERM)
        _ = signal.signal(signal.SIGINT, _handle_stop)
        _ = signal.signal(signal.SIGTERM, _handle_stop)
        try:
            self._cursor_store.acquire_lock()
            bot_id = self.preflight()
            LOGGER.info("Preflight Telegram ok para bot_id=%s", bot_id)
            failures = 0
            cycles = 0
            while not stop_requested and (max_cycles is None or cycles < max_cycles):
                cycles += 1
                try:
                    result = self.poll_once(bot_id)
                except TelegramApiError as error:
                    failures += 1
                    LOGGER.warning("Error recuperable de Bot API: %s", error)
                else:
                    if result.failed_update_id is not None:
                        failures += 1
                        LOGGER.warning(
                            "Reintento pendiente update_id=%s (%s)",
                            result.failed_update_id,
                            result.error,
                        )
                    else:
                        failures = 0
                        if result.fetched > 0:
                            LOGGER.info(
                                "Ciclo ok fetched=%d accepted=%d next_offset=%s",
                                result.fetched,
                                result.accepted,
                                result.next_offset,
                            )
                        continue
                if stop_requested or (max_cycles is not None and cycles >= max_cycles):
                    break
                delay = min(
                    self._settings.max_backoff_seconds,
                    float(1 << min(failures - 1, 5)),
                )
                sleep_fn(delay)
        finally:
            _ = signal.signal(signal.SIGINT, prev_int)
            _ = signal.signal(signal.SIGTERM, prev_term)
            self._cursor_store.release_lock()
        return 0


class _CliArgs(argparse.Namespace):
    once: bool = False
    check_only: bool = False
    delete_webhook: bool = False
    cursor_file: Path | None = None
    timeout: int = 25
    limit: int = 100


class RedactTokenFilter(logging.Filter):
    """Scrub Telegram bot tokens from every emitted log record."""

    @override
    def filter(self, record: logging.LogRecord) -> bool:
        rendered = redact_secret(record.getMessage())
        record.msg = rendered
        record.args = ()
        return True


def configure_logging() -> None:
    """Configure root logging with httpx2 noise suppressed and token redaction."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    logging.getLogger("httpcore2").setLevel(logging.WARNING)
    token_filter = RedactTokenFilter()
    root_logger = logging.getLogger()
    root_logger.addFilter(token_filter)
    for handler in root_logger.handlers:
        handler.addFilter(token_filter)


def main() -> int:
    """CLI entrypoint for the private Telegram poller."""
    configure_logging()
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--once", action="store_true")
    _ = parser.add_argument("--check-only", action="store_true")
    _ = parser.add_argument("--delete-webhook", action="store_true")
    _ = parser.add_argument("--cursor-file", type=Path, default=None)
    _ = parser.add_argument("--timeout", type=int, default=25)
    _ = parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args(namespace=_CliArgs())

    try:
        settings = PollerSettings.from_environment(
            cursor_file=args.cursor_file,
            poll_timeout_seconds=args.timeout,
            poll_limit=args.limit,
            delete_webhook=args.delete_webhook,
        )
        with TelegramPoller(settings) as poller:
            if args.check_only:
                bot_id = poller.preflight()
                print(f"Telegram poller preflight OK (bot_id={bot_id})")
                return 0
            if args.once:
                result = poller.run_once()
                print(result.model_dump_json(indent=2))
                return 0 if result.failed_update_id is None else 1
            return poller.run_forever()
    except PollerError as error:
        print(f"Telegram poller blocked: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
