"""Verified USD/COP TRM lookup with strict TTL and validity-window caching."""

from __future__ import annotations

import socket
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal  # noqa: TC003 - Pydantic resolves this annotation at runtime.
from typing import (
    TYPE_CHECKING,
    Annotated,
    ClassVar,
    Final,
    Literal,
    Protocol,
    Self,
    override,
)
from zoneinfo import ZoneInfo

import httpx2
from app.services.optimizer import TrmSnapshot
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import TracebackType

TRM_SOURCE_URL: Final = "https://www.datos.gov.co/resource/32sa-8pi3.json"
BOGOTA_TZ: Final = ZoneInfo("America/Bogota")
_TRM_PAIR: Final = "USD/COP"
_LIMITS: httpx2.Limits = httpx2.Limits(
    max_connections=200,
    max_keepalive_connections=40,
    keepalive_expiry=30.0,
)
_TIMEOUT: httpx2.Timeout = httpx2.Timeout(
    connect=5.0,
    read=30.0,
    write=10.0,
    pool=10.0,
)
_SOCKET_OPTIONS: list[tuple[int, int, int]] = [
    (socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
]
_DEFAULT_TTL_SECONDS: Final = 3600
_MAX_TTL_SECONDS: Final = 86400


class SocrataTrmRecord(BaseModel):
    """Official Socrata record returned by datos.gov.co resource `32sa-8pi3`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(frozen=True)

    valor: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    unidad: Literal["COP"]
    vigenciadesde: datetime
    vigenciahasta: datetime

    def covers(self, business_date: date) -> bool:
        """Check inclusive Colombian calendar date bounds."""
        return self.vigenciadesde.date() <= business_date <= self.vigenciahasta.date()


class CachedTrmEntry(BaseModel):
    """Immutable cached TRM snapshot bounded by TTL and official validity."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    business_date: date
    pair: Literal["USD/COP"] = "USD/COP"
    value: Annotated[Decimal, Field(gt=0, allow_inf_nan=False)]
    unit: Literal["COP"] = "COP"
    valid_from: date
    valid_to: date
    source: str = Field(min_length=1)
    retrieved_at: datetime
    expires_at: datetime

    def covers(self, business_date: date) -> bool:
        """Return True only when the snapshot applies to `business_date`."""
        return self.valid_from <= business_date <= self.valid_to

    def is_fresh(self, now_utc: datetime) -> bool:
        """Return True strictly before TTL or official validity expiration."""
        current = (
            now_utc.astimezone(UTC)
            if now_utc.tzinfo is not None
            else now_utc.replace(tzinfo=UTC)
        )
        expiry = (
            self.expires_at.astimezone(UTC)
            if self.expires_at.tzinfo is not None
            else self.expires_at.replace(tzinfo=UTC)
        )
        return expiry > current

    def to_optimizer_snapshot(self) -> TrmSnapshot:
        """Convert this cached rate into an optimizer `TrmSnapshot`."""
        retrieved = (
            self.retrieved_at.astimezone(UTC)
            if self.retrieved_at.tzinfo is not None
            else self.retrieved_at.replace(tzinfo=UTC)
        )
        return TrmSnapshot(
            pair=self.pair,
            value=self.value,
            valid_from=self.valid_from,
            valid_to=self.valid_to,
            retrieved_at=retrieved.isoformat(),
            source=self.source,
        )


@dataclass(frozen=True, slots=True)
class TrmUnavailableError(Exception):
    """Raised whenever no fresh, date-valid official TRM rate can be confirmed."""

    business_date: date
    reason: str

    @override
    def __str__(self) -> str:
        """Return an actionable message explaining the blocked TRM lookup."""
        return f"TRM no disponible para {self.business_date}: {self.reason}"


class TrmCacheStore(Protocol):
    """Storage interface for date-keyed USD/COP TRM entries."""

    def get(
        self, business_date: date, pair: Literal["USD/COP"] = "USD/COP"
    ) -> CachedTrmEntry | None:
        """Fetch an entry for `(business_date, pair)`, or None if absent."""
        ...

    def put(self, entry: CachedTrmEntry) -> None:
        """Persist or replace an entry for `(entry.business_date, entry.pair)`."""
        ...


class InMemoryTrmCache:
    """Process-local dictionary store implementing `TrmCacheStore`."""

    _entries: dict[tuple[date, Literal["USD/COP"]], CachedTrmEntry]

    def __init__(self) -> None:
        """Initialize an empty in-memory TRM store."""
        self._entries = {}

    def get(
        self, business_date: date, pair: Literal["USD/COP"] = "USD/COP"
    ) -> CachedTrmEntry | None:
        """Return cached TRM entry for `(business_date, pair)` if present."""
        return self._entries.get((business_date, pair))

    def put(self, entry: CachedTrmEntry) -> None:
        """Insert or update the entry keyed by `(entry.business_date, entry.pair)`."""
        self._entries[(entry.business_date, entry.pair)] = entry


def _bogota_day_end_utc(valid_to: date) -> datetime:
    next_midnight_bogota = datetime.combine(
        valid_to + timedelta(days=1), time.min, tzinfo=BOGOTA_TZ
    )
    return next_midnight_bogota.astimezone(UTC)


class TrmService:
    """Fetches and caches official Socrata TRM rates with fail-closed behavior."""

    _client: httpx2.Client
    _cache: TrmCacheStore
    _source_url: str
    _clock: Callable[[], datetime]

    def __init__(
        self,
        *,
        cache: TrmCacheStore | None = None,
        transport: httpx2.BaseTransport | None = None,
        source_url: str = TRM_SOURCE_URL,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        """Configure HTTP transport, cache backend, and clock."""
        effective_transport = (
            transport
            if transport is not None
            else httpx2.HTTPTransport(
                http2=True,
                retries=3,
                limits=_LIMITS,
                socket_options=_SOCKET_OPTIONS,
            )
        )
        self._client = httpx2.Client(
            transport=effective_transport,
            timeout=_TIMEOUT,
            follow_redirects=True,
        )
        self._cache = cache if cache is not None else InMemoryTrmCache()
        self._source_url = source_url
        self._clock = clock if clock is not None else lambda: datetime.now(UTC)

    def close(self) -> None:
        """Close the underlying `httpx2.Client` connection pool."""
        self._client.close()

    def __enter__(self) -> Self:
        """Enter context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Close the underlying client when exiting context."""
        self.close()

    def _current_utc(self) -> datetime:
        now = self._clock()
        return (
            now.astimezone(UTC) if now.tzinfo is not None else now.replace(tzinfo=UTC)
        )

    def get_rate(
        self,
        business_date: date | None = None,
        *,
        ttl_seconds: int = _DEFAULT_TTL_SECONDS,
    ) -> CachedTrmEntry:
        """Return a fresh, valid official USD/COP TRM entry or raise fail-closed."""
        if not (1 <= ttl_seconds <= _MAX_TTL_SECONDS):
            msg = "ttl_seconds must stay between 1 and 86400."
            raise ValueError(msg)

        now_utc = self._current_utc()
        resolved_date = (
            business_date
            if business_date is not None
            else now_utc.astimezone(BOGOTA_TZ).date()
        )

        cached = self._cache.get(resolved_date, _TRM_PAIR)
        if (
            cached is not None
            and cached.is_fresh(now_utc)
            and cached.covers(resolved_date)
        ):
            return cached

        day = resolved_date.isoformat()
        try:
            response = self._client.get(
                self._source_url,
                params={
                    "$where": (
                        f"vigenciadesde <= '{day}T00:00:00' "
                        f"AND vigenciahasta >= '{day}T00:00:00'"
                    ),
                    "$order": "vigenciadesde DESC",
                    "$limit": "1",
                },
            )
            _ = response.raise_for_status()
            records = TypeAdapter(list[SocrataTrmRecord]).validate_json(
                response.content
            )
        except (httpx2.HTTPError, ValidationError) as error:
            raise TrmUnavailableError(
                business_date=resolved_date,
                reason=f"fallo consultando fuente oficial ({type(error).__name__})",
            ) from error

        if len(records) != 1 or not records[0].covers(resolved_date):
            raise TrmUnavailableError(
                business_date=resolved_date,
                reason="no existe registro oficial vigente para la fecha comercial",
            )

        record = records[0]
        ttl_expiry = now_utc + timedelta(seconds=ttl_seconds)
        validity_cap = _bogota_day_end_utc(record.vigenciahasta.date())
        expires_at = min(ttl_expiry, validity_cap)
        if expires_at <= now_utc:
            raise TrmUnavailableError(
                business_date=resolved_date,
                reason="la vigencia oficial de la tasa consultada ya expiró",
            )

        entry = CachedTrmEntry(
            business_date=resolved_date,
            pair=_TRM_PAIR,
            value=record.valor,
            unit=record.unidad,
            valid_from=record.vigenciadesde.date(),
            valid_to=record.vigenciahasta.date(),
            source=self._source_url,
            retrieved_at=now_utc,
            expires_at=expires_at,
        )
        self._cache.put(entry)
        return entry
