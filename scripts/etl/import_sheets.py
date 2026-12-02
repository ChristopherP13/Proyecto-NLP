#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["httpx2[http2,brotli,zstd]==2.16.2", "pydantic>=2.12,<3"]
# ///

# ─── How to run ───
# 1. Install pinned uv and generate processed CSVs:
#      bash scripts/setup/bootstrap_uv.sh && make sync
#      ./.tools/uv run python scripts/etl/format_sheets.py
# 2. Plan / dry-run (0 external requests):
#      ./.tools/uv run --script scripts/etl/import_sheets.py \
#        --dry-run --dataset historical
#      ./.tools/uv run --script scripts/etl/import_sheets.py \
#        --dry-run --dataset synthetic
# 3. Apply (only with explicit authorization, spreadsheet ID, OAuth token,
#    and exact confirmation token shown by --dry-run):
#      GOOGLE_SHEETS_ACCESS_TOKEN=... ./.tools/uv run --script \
#        scripts/etl/import_sheets.py --apply --dataset historical \
#        --spreadsheet-id <ID> --confirm-token <TOKEN_FROM_DRY_RUN>
# ──────────────────

"""Prepare and optionally apply separated AdventureWorks and synthetic Sheets loads."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import socket
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import ClassVar, Final, Literal, Protocol
from urllib.parse import quote

import httpx2
from pydantic import BaseModel, ConfigDict

type DatasetSelection = Literal["historical", "synthetic", "all"]

HISTORICAL_SOURCES: Final[frozenset[str]] = frozenset(
    {"adventureworks_original", "adventureworks_derived"}
)
SYNTHETIC_SOURCES: Final[frozenset[str]] = frozenset({"synthetic_demo"})
OPERATIONAL_SOURCES: Final[frozenset[str]] = frozenset(
    {"external_verified", "business_sheet"}
)
ALLOWED_PROVENANCE: Final[frozenset[str]] = (
    HISTORICAL_SOURCES | SYNTHETIC_SOURCES | OPERATIONAL_SOURCES
)
ALLOWED_CURRENCIES: Final[frozenset[str]] = frozenset({"COP", "USD"})
PROVENANCE_REQUIRED_TABS: Final[frozenset[str]] = frozenset(
    {"Products", "Suppliers", "SupplierOffers", "Inventory", "CommercialPolicies"}
)

SHEET_SCHEMAS: Final[dict[str, tuple[str, ...]]] = {
    "Products": (
        "product_id",
        "sku",
        "nombre_original",
        "nombre_espanol",
        "categoria",
        "subcategoria",
        "marca",
        "descripcion",
        "especificaciones_json",
        "reference_cost",
        "reference_price",
        "currency_code",
        "status",
        "source",
        "source_record_id",
    ),
    "Suppliers": (
        "supplier_id",
        "nombre",
        "pais",
        "currency_code",
        "status",
        "contacto",
        "contact_source",
        "condiciones_json",
        "source",
        "source_record_id",
    ),
    "SupplierOffers": (
        "offer_id",
        "supplier_id",
        "product_id",
        "unit_cost",
        "source_currency",
        "offer_status",
        "min_qty",
        "max_qty",
        "lead_days",
        "warranty_months",
        "availability",
        "availability_source",
        "reference_date",
        "valid_from",
        "valid_to",
        "source",
        "source_record_id",
    ),
    "Inventory": (
        "product_id",
        "quantity",
        "location",
        "status",
        "updated_at",
        "source",
    ),
    "Customers": (
        "customer_id",
        "telegram_user_id",
        "telegram_chat_id",
        "display_name",
        "registered_at",
        "status",
    ),
    "Quotes": (
        "quote_id",
        "customer_id",
        "session_id",
        "request_id",
        "proposal_id",
        "version",
        "snapshot_hash",
        "created_at",
        "status",
        "budget",
        "currency_code",
        "internal_cost_total",
        "sale_total",
        "estimated_profit",
        "estimated_margin",
        "trm_pair",
        "trm_value",
        "trm_valid_from",
        "trm_valid_to",
        "trm_retrieved_at",
        "trm_source",
        "business_date",
        "valid_until",
        "tax_treatment",
        "notes",
        "operation_id",
    ),
    "QuoteDetails": (
        "quote_id",
        "line_id",
        "product_id",
        "supplier_id",
        "offer_id",
        "quantity",
        "source_unit_cost",
        "source_currency",
        "internal_unit_cost_cop",
        "sale_unit_price",
        "sale_currency",
        "subtotal",
        "lead_days",
        "source",
        "source_record_id",
        "operation_id",
    ),
    "Orders": (
        "order_id",
        "quote_id",
        "customer_id",
        "created_at",
        "status",
        "total",
        "currency_code",
        "estimated_delivery",
        "updated_at",
        "operation_id",
    ),
    "OrderDetails": (
        "order_id",
        "line_id",
        "product_id",
        "supplier_id",
        "quantity",
        "sale_unit_price",
        "subtotal",
        "currency_code",
        "operation_id",
    ),
    "OrderStatusHistory": (
        "event_id",
        "order_id",
        "previous_status",
        "new_status",
        "occurred_at",
        "actor_id",
        "actor_role",
        "operation_id",
    ),
    "CommercialPolicies": (
        "policy_id",
        "min_margin",
        "discount_limit",
        "logistics_cost",
        "currency_code",
        "tax_treatment",
        "quote_validity_minutes",
        "ranking_weights_json",
        "availability_rule",
        "valid_from",
        "valid_to",
        "source",
    ),
    "Audit": (
        "operation_id",
        "actor_id",
        "actor_role",
        "channel",
        "operation",
        "occurred_at",
        "result",
        "record_id",
        "request_id",
    ),
}

LIMITS: httpx2.Limits = httpx2.Limits(
    max_connections=200,
    max_keepalive_connections=40,
    keepalive_expiry=30.0,
)
TIMEOUT: httpx2.Timeout = httpx2.Timeout(
    connect=5.0,
    read=30.0,
    write=10.0,
    pool=10.0,
)
SOCKET_OPTIONS: list[tuple[int, int, int]] = [
    (socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
]
SHEETS_API_BASE: Final[str] = "https://sheets.googleapis.com/v4/spreadsheets"


class SheetImportError(ValueError):
    """Raised when input CSVs or confirmation controls fail validation."""


class TabImportPlan(BaseModel):
    """Planned write payload summary for a single Google Sheet tab."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    tab_name: str
    headers: tuple[str, ...]
    selected_rows: int
    skipped_other_dataset_rows: int
    provenance_counts: dict[str, int]
    currencies_present: tuple[str, ...]
    historical_unspecified_currency_rows: int


class ImportPlan(BaseModel):
    """Complete deterministic plan produced before any Sheets write."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    input_dir: str
    dataset: DatasetSelection
    mode: Literal["dry_run", "apply"]
    plan_sha256: str
    confirm_token: str
    total_selected_rows: int
    external_requests_sent: int
    tabs: tuple[TabImportPlan, ...]
    notes: str


class TabWriteBatch(BaseModel):
    """Materialized header+rows payload for a single tab during `--apply`."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    tab_name: str
    values: tuple[tuple[str, ...], ...]


class SheetsBatchWriter(Protocol):
    """Abstract writer port enabling deterministic offline tests for `--apply`."""

    def write_tab(self, spreadsheet_id: str, batch: TabWriteBatch) -> None:
        """Write one tab values batch (header + selected rows) to a spreadsheet."""
        ...


class HttpxSheetsBatchWriter:
    """HTTP/2 Google Sheets API v4 writer configured per project guidelines."""

    _access_token: str
    _client: httpx2.Client

    def __init__(self, access_token: str) -> None:
        """Initialize authenticated httpx2 client without storing token in logs."""
        cleaned = access_token.strip()
        if not cleaned:
            msg = "Missing GOOGLE_SHEETS_ACCESS_TOKEN for external Sheets apply."
            raise SheetImportError(msg)
        self._access_token = cleaned
        self._client = httpx2.Client(
            base_url=SHEETS_API_BASE,
            headers={"Authorization": f"Bearer {self._access_token}"},
            timeout=TIMEOUT,
            transport=httpx2.HTTPTransport(
                http2=True,
                retries=2,
                limits=LIMITS,
                socket_options=SOCKET_OPTIONS,
            ),
            follow_redirects=False,
        )

    def write_tab(self, spreadsheet_id: str, batch: TabWriteBatch) -> None:
        """Update one tab range cleanly using Google Sheets API v4 values.update."""
        encoded_range = quote(f"{batch.tab_name}!A1", safe="!:")
        path = f"/{quote(spreadsheet_id, safe='')}/values/{encoded_range}"
        try:
            response = self._client.put(
                path,
                params={"valueInputOption": "RAW"},
                json={"range": f"{batch.tab_name}!A1", "values": batch.values},
            )
            _ = response.raise_for_status()
        except httpx2.HTTPError as error:
            msg = f"Google Sheets write failed for tab {batch.tab_name}: {error}"
            raise SheetImportError(msg) from error

    def close(self) -> None:
        """Close underlying httpx2 connection pool."""
        self._client.close()


def _parse_positive_decimal(raw_value: str, field_name: str, tab_name: str) -> Decimal:
    cleaned = raw_value.strip()
    if not cleaned:
        msg = f"{tab_name}: empty {field_name} is not allowed"
        raise SheetImportError(msg)
    try:
        parsed = Decimal(cleaned)
    except InvalidOperation as error:
        msg = f"{tab_name}: invalid Decimal in {field_name}: {cleaned!r}"
        raise SheetImportError(msg) from error
    if parsed <= Decimal(0):
        msg = f"{tab_name}: {field_name} must be > 0, got {parsed}"
        raise SheetImportError(msg)
    return parsed


def _parse_non_negative_decimal(
    raw_value: str, field_name: str, tab_name: str
) -> Decimal:
    cleaned = raw_value.strip()
    if not cleaned:
        msg = f"{tab_name}: empty {field_name} is not allowed"
        raise SheetImportError(msg)
    try:
        parsed = Decimal(cleaned)
    except InvalidOperation as error:
        msg = f"{tab_name}: invalid Decimal in {field_name}: {cleaned!r}"
        raise SheetImportError(msg) from error
    if parsed < Decimal(0):
        msg = f"{tab_name}: {field_name} must be >= 0, got {parsed}"
        raise SheetImportError(msg)
    return parsed


def _validate_iso_date_window(tab_name: str, row: dict[str, str]) -> None:
    valid_from_raw = row.get("valid_from", "").strip()
    valid_to_raw = row.get("valid_to", "").strip()
    if not valid_from_raw or not valid_to_raw:
        msg = f"{tab_name}: valid_from and valid_to are mandatory"
        raise SheetImportError(msg)
    try:
        valid_from = date.fromisoformat(valid_from_raw[:10])
        valid_to = date.fromisoformat(valid_to_raw[:10])
    except ValueError as error:
        msg = f"{tab_name}: invalid ISO dates {valid_from_raw!r} / {valid_to_raw!r}"
        raise SheetImportError(msg) from error
    if valid_from > valid_to:
        msg = f"{tab_name}: valid_from {valid_from} > valid_to {valid_to}"
        raise SheetImportError(msg)


def _validate_offer_row(row: dict[str, str]) -> str:
    currency = row.get("source_currency", "").strip().upper()
    if currency not in ALLOWED_CURRENCIES:
        msg = f"SupplierOffers: source_currency must be COP/USD, got {currency!r}"
        raise SheetImportError(msg)
    _ = _parse_positive_decimal(row.get("unit_cost", ""), "unit_cost", "SupplierOffers")
    _validate_iso_date_window("SupplierOffers", row)
    return currency


def _validate_policy_row(row: dict[str, str]) -> str:
    currency = row.get("currency_code", "").strip().upper()
    if currency not in ALLOWED_CURRENCIES:
        msg = f"CommercialPolicies: currency_code must be COP/USD, got {currency!r}"
        raise SheetImportError(msg)
    margin = _parse_non_negative_decimal(
        row.get("min_margin", ""), "min_margin", "CommercialPolicies"
    )
    if margin >= Decimal(1):
        msg = f"CommercialPolicies: min_margin must be < 1, got {margin}"
        raise SheetImportError(msg)
    _ = _parse_non_negative_decimal(
        row.get("logistics_cost", ""), "logistics_cost", "CommercialPolicies"
    )
    _validate_iso_date_window("CommercialPolicies", row)
    return currency


def _validate_catalog_currency(
    tab_name: str, row: dict[str, str], source: str
) -> tuple[str | None, bool]:
    raw_currency = row.get("currency_code", "").strip().upper()
    if raw_currency:
        if raw_currency not in ALLOWED_CURRENCIES:
            msg = f"{tab_name}: unsupported currency_code {raw_currency!r}"
            raise SheetImportError(msg)
        return raw_currency, False
    if source in HISTORICAL_SOURCES:
        return None, True
    msg = f"{tab_name}: non-historical row requires explicit currency_code"
    raise SheetImportError(msg)


def _validate_selected_row(
    tab_name: str, row: dict[str, str]
) -> tuple[str, str | None, bool]:
    source = row.get("source", "").strip()
    if tab_name in PROVENANCE_REQUIRED_TABS and source not in ALLOWED_PROVENANCE:
        msg = f"{tab_name}: invalid or missing provenance source {source!r}"
        raise SheetImportError(msg)

    if tab_name == "SupplierOffers":
        return source, _validate_offer_row(row), False
    if tab_name == "CommercialPolicies":
        return source, _validate_policy_row(row), False
    if tab_name in {"Products", "Suppliers"}:
        currency, unspecified_historical = _validate_catalog_currency(
            tab_name, row, source
        )
        return source, currency, unspecified_historical
    return source, None, False


def _matches_dataset(source: str, dataset: DatasetSelection) -> bool:
    if dataset == "historical":
        return source in HISTORICAL_SOURCES
    if dataset == "synthetic":
        return source in SYNTHETIC_SOURCES
    return True


def _read_validated_csv(
    csv_path: Path, expected_headers: tuple[str, ...]
) -> list[dict[str, str]]:
    if not csv_path.is_file():
        msg = f"Missing expected sheet CSV: {csv_path}"
        raise SheetImportError(msg)
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or tuple(reader.fieldnames) != expected_headers:
            msg = (
                f"Header mismatch in {csv_path.name}: "
                f"expected {expected_headers}, got {reader.fieldnames}"
            )
            raise SheetImportError(msg)
        return list(reader)


def _compute_plan_digest(
    dataset: DatasetSelection, batches: list[TabWriteBatch]
) -> str:
    canonical = json.dumps(
        {
            "dataset": dataset,
            "batches": [batch.model_dump(mode="json") for batch in batches],
        },
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def build_import_plan(
    input_dir: Path,
    dataset: DatasetSelection,
) -> tuple[ImportPlan, list[TabWriteBatch]]:
    """Build and validate a deterministic Sheets import plan without network I/O."""
    tab_plans: list[TabImportPlan] = []
    batches: list[TabWriteBatch] = []
    total_selected = 0

    for tab_name, expected_headers in SHEET_SCHEMAS.items():
        rows = _read_validated_csv(input_dir / f"{tab_name}.csv", expected_headers)
        selected_tuples: list[tuple[str, ...]] = [expected_headers]
        provenance_counts: dict[str, int] = {}
        currencies: set[str] = set()
        skipped = 0
        unspecified_historical = 0

        for row in rows:
            source = row.get("source", "").strip()
            if (
                tab_name in PROVENANCE_REQUIRED_TABS
                and source not in ALLOWED_PROVENANCE
            ):
                msg = f"{tab_name}: invalid or missing provenance source {source!r}"
                raise SheetImportError(msg)

            if tab_name in PROVENANCE_REQUIRED_TABS and not _matches_dataset(
                source, dataset
            ):
                skipped += 1
                continue

            validated_source, currency, is_unspecified = _validate_selected_row(
                tab_name, row
            )
            label = validated_source or "empty_operational_tab"
            provenance_counts[label] = provenance_counts.get(label, 0) + 1
            if currency is not None:
                currencies.add(currency)
            if is_unspecified:
                unspecified_historical += 1
            selected_tuples.append(tuple(row[col] for col in expected_headers))

        selected_count = len(selected_tuples) - 1
        total_selected += selected_count
        tab_plans.append(
            TabImportPlan(
                tab_name=tab_name,
                headers=expected_headers,
                selected_rows=selected_count,
                skipped_other_dataset_rows=skipped,
                provenance_counts=provenance_counts,
                currencies_present=tuple(sorted(currencies)),
                historical_unspecified_currency_rows=unspecified_historical,
            )
        )
        batches.append(TabWriteBatch(tab_name=tab_name, values=tuple(selected_tuples)))

    plan_sha256 = _compute_plan_digest(dataset, batches)
    confirm_token = f"APPLY:{dataset}:{plan_sha256[:12]}"
    plan = ImportPlan(
        input_dir=str(input_dir),
        dataset=dataset,
        mode="dry_run",
        plan_sha256=plan_sha256,
        confirm_token=confirm_token,
        total_selected_rows=total_selected,
        external_requests_sent=0,
        tabs=tuple(tab_plans),
        notes=(
            "Plan verificado localmente. AdventureWorks conserva procedencia histórica "
            "sin moneda inventada; registros sintéticos requieren "
            "source=synthetic_demo y moneda explícita."
        ),
    )
    return plan, batches


class ApplyOptions(BaseModel):
    """Explicit authorization options required before external Sheets apply."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    spreadsheet_id: str | None = None
    confirm_token: str | None = None


def execute_import(
    input_dir: Path,
    *,
    dataset: DatasetSelection = "historical",
    apply: bool = False,
    options: ApplyOptions | None = None,
    writer: SheetsBatchWriter | None = None,
) -> ImportPlan:
    """Validate and either dry-run or guardedly apply a Sheets import."""
    plan, batches = build_import_plan(input_dir, dataset)
    if not apply:
        return plan

    resolved = options or ApplyOptions()
    target_sheet = (resolved.spreadsheet_id or "").strip()
    if not target_sheet:
        msg = "--apply requires --spreadsheet-id."
        raise SheetImportError(msg)

    provided_token = (resolved.confirm_token or "").strip()
    if not provided_token:
        msg = (
            "--apply requires --confirm-token matching dry-run output "
            f"({plan.confirm_token})."
        )
        raise SheetImportError(msg)
    if provided_token != plan.confirm_token:
        msg = (
            f"Invalid --confirm-token: expected {plan.confirm_token}, "
            f"got {provided_token!r}."
        )
        raise SheetImportError(msg)

    owns_writer = False
    active_writer: SheetsBatchWriter
    if writer is not None:
        active_writer = writer
    else:
        token = os.environ.get("GOOGLE_SHEETS_ACCESS_TOKEN", "")
        active_writer = HttpxSheetsBatchWriter(token)
        owns_writer = True

    requests_sent = 0
    try:
        for batch in batches:
            if len(batch.values) <= 1:
                continue
            active_writer.write_tab(target_sheet, batch)
            requests_sent += 1
    finally:
        if owns_writer and isinstance(active_writer, HttpxSheetsBatchWriter):
            active_writer.close()

    return plan.model_copy(
        update={"mode": "apply", "external_requests_sent": requests_sent}
    )


class _ImportArgs(argparse.Namespace):
    input_dir: Path
    dataset: DatasetSelection
    dry_run: bool
    apply: bool
    spreadsheet_id: str | None
    confirm_token: str | None
    report: Path | None

    def __init__(self) -> None:
        super().__init__()
        self.input_dir = Path("data/processed/sheets")
        self.dataset = "historical"
        self.dry_run = True
        self.apply = False
        self.spreadsheet_id = None
        self.confirm_token = None
        self.report = None


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for controlled Google Sheets import planning and apply."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--input-dir", type=Path)
    _ = parser.add_argument(
        "--dataset",
        choices=("historical", "synthetic", "all"),
        default="historical",
    )
    mode_group = parser.add_mutually_exclusive_group()
    _ = mode_group.add_argument("--dry-run", action="store_true", dest="dry_run")
    _ = mode_group.add_argument("--apply", action="store_true", dest="apply")
    _ = parser.add_argument("--spreadsheet-id")
    _ = parser.add_argument("--confirm-token")
    _ = parser.add_argument("--report", type=Path)
    args = _ImportArgs()
    _ = parser.parse_args(argv, namespace=args)

    try:
        result = execute_import(
            args.input_dir,
            dataset=args.dataset,
            apply=args.apply,
            options=ApplyOptions(
                spreadsheet_id=args.spreadsheet_id,
                confirm_token=args.confirm_token,
            ),
        )
    except SheetImportError as error:
        print(f"ERROR: {error}")
        return 1

    rendered = json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=False)
    if args.report is not None:
        _ = args.report.parent.mkdir(parents=True, exist_ok=True)
        _ = args.report.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
