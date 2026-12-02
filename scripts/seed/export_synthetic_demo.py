#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["pydantic>=2.12,<3"]
# ///

# ─── How to run ───
# 1. Install pinned uv and generate sheets:
#      bash scripts/setup/bootstrap_uv.sh && make sync
#      ./.tools/uv run python scripts/etl/format_sheets.py
# 2. Export validated synthetic_demo CSVs and manifest:
#      ./.tools/uv run --script scripts/seed/export_synthetic_demo.py \
#        --input-dir data/processed/sheets \
#        --output-dir output/synthetic_demo
# ──────────────────

"""Export validated synthetic_demo rows isolated from historical AdventureWorks."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import ClassVar, Final

from pydantic import BaseModel, ConfigDict

SYNTHETIC_SOURCE: Final[str] = "synthetic_demo"
HISTORICAL_SOURCES: Final[frozenset[str]] = frozenset(
    {"adventureworks_original", "adventureworks_derived"}
)
ALLOWED_CURRENCIES: Final[frozenset[str]] = frozenset({"COP", "USD"})
SYNTHETIC_TABS: Final[tuple[str, ...]] = (
    "Suppliers",
    "SupplierOffers",
    "CommercialPolicies",
)


class SyntheticExportError(ValueError):
    """Raised when synthetic_demo validation detects missing or invalid fields."""


class SyntheticTabSummary(BaseModel):
    """Summary for one exported synthetic_demo CSV tab."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    tab_name: str
    row_count: int
    excluded_historical_rows: int
    sha256: str


class SyntheticExportManifest(BaseModel):
    """Manifest produced alongside isolated synthetic_demo CSV files."""

    model_config: ClassVar[ConfigDict] = ConfigDict(extra="forbid", frozen=True)

    source_label: str
    input_dir: str
    output_dir: str
    tabs: tuple[SyntheticTabSummary, ...]
    total_synthetic_rows: int
    notes: str


def _parse_positive_decimal(raw_value: str, field_name: str, tab_name: str) -> Decimal:
    cleaned = raw_value.strip()
    if not cleaned:
        msg = f"{tab_name}: missing numeric value in {field_name}"
        raise SyntheticExportError(msg)
    try:
        parsed = Decimal(cleaned)
    except InvalidOperation as error:
        msg = f"{tab_name}: invalid Decimal in {field_name}: {cleaned!r}"
        raise SyntheticExportError(msg) from error
    if parsed <= Decimal(0):
        msg = f"{tab_name}: {field_name} must be > 0, got {parsed}"
        raise SyntheticExportError(msg)
    return parsed


def _validate_synthetic_row(tab_name: str, row: dict[str, str]) -> None:
    if tab_name == "SupplierOffers":
        currency = row.get("source_currency", "").strip().upper()
        if currency not in ALLOWED_CURRENCIES:
            msg = f"SupplierOffers: invalid source_currency {currency!r}"
            raise SyntheticExportError(msg)
        _ = _parse_positive_decimal(row.get("unit_cost", ""), "unit_cost", tab_name)
        valid_from_raw = row.get("valid_from", "").strip()
        valid_to_raw = row.get("valid_to", "").strip()
        try:
            valid_from = date.fromisoformat(valid_from_raw)
            valid_to = date.fromisoformat(valid_to_raw)
        except ValueError as error:
            msg = (
                "SupplierOffers: valid_from/valid_to must be ISO dates: "
                f"{valid_from_raw!r} .. {valid_to_raw!r}"
            )
            raise SyntheticExportError(msg) from error
        if valid_from > valid_to:
            msg = f"SupplierOffers: valid_from {valid_from} > valid_to {valid_to}"
            raise SyntheticExportError(msg)
    elif tab_name == "CommercialPolicies":
        currency = row.get("currency_code", "").strip().upper()
        if currency not in ALLOWED_CURRENCIES:
            msg = f"CommercialPolicies: invalid currency_code {currency!r}"
            raise SyntheticExportError(msg)
        _ = _parse_positive_decimal(
            row.get("logistics_cost", ""), "logistics_cost", tab_name
        )


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    if not path.is_file():
        msg = f"Missing expected input CSV: {path}"
        raise SyntheticExportError(msg)
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            msg = f"CSV missing header row: {path}"
            raise SyntheticExportError(msg)
        headers = list(reader.fieldnames)
        if "source" not in headers:
            msg = f"CSV missing mandatory 'source' column: {path}"
            raise SyntheticExportError(msg)
        return headers, list(reader)


def _write_csv(path: Path, headers: list[str], rows: list[dict[str, str]]) -> str:
    _ = path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_synthetic_demo(
    input_dir: Path,
    output_dir: Path,
    *,
    manifest_path: Path | None = None,
) -> SyntheticExportManifest:
    """Isolate validated synthetic_demo records from formatted sheet CSVs."""
    summaries: list[SyntheticTabSummary] = []
    total_rows = 0

    for tab_name in SYNTHETIC_TABS:
        headers, rows = _read_csv(input_dir / f"{tab_name}.csv")
        synthetic_rows: list[dict[str, str]] = []
        excluded_historical = 0

        for row in rows:
            source_value = row.get("source", "").strip()
            if source_value == SYNTHETIC_SOURCE:
                _validate_synthetic_row(tab_name, row)
                synthetic_rows.append(row)
            elif source_value in HISTORICAL_SOURCES:
                excluded_historical += 1
            else:
                msg = (
                    f"{tab_name}: unsupported source value {source_value!r}; "
                    "cannot classify safely"
                )
                raise SyntheticExportError(msg)

        digest = _write_csv(output_dir / f"{tab_name}.csv", headers, synthetic_rows)
        total_rows += len(synthetic_rows)
        summaries.append(
            SyntheticTabSummary(
                tab_name=tab_name,
                row_count=len(synthetic_rows),
                excluded_historical_rows=excluded_historical,
                sha256=digest,
            )
        )

    manifest = SyntheticExportManifest(
        source_label=SYNTHETIC_SOURCE,
        input_dir=str(input_dir),
        output_dir=str(output_dir),
        tabs=tuple(summaries),
        total_synthetic_rows=total_rows,
        notes=(
            "Datos sintéticos de demostración separados del catálogo histórico "
            "AdventureWorks; nunca presentar como ofertas reales vigentes."
        ),
    )
    target_manifest = manifest_path or (output_dir / "synthetic-manifest.json")
    _ = target_manifest.parent.mkdir(parents=True, exist_ok=True)
    _ = target_manifest.write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, ensure_ascii=False)
        + "\n",
        encoding="utf-8",
    )
    return manifest


class _ExportArgs(argparse.Namespace):
    input_dir: Path
    output_dir: Path
    manifest: Path | None

    def __init__(self) -> None:
        super().__init__()
        self.input_dir = Path("data/processed/sheets")
        self.output_dir = Path("output/synthetic_demo")
        self.manifest = None


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint to export isolated synthetic_demo records."""
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--input-dir", type=Path)
    _ = parser.add_argument("--output-dir", type=Path)
    _ = parser.add_argument("--manifest", type=Path)
    args = _ExportArgs()
    _ = parser.parse_args(argv, namespace=args)

    try:
        manifest = export_synthetic_demo(
            args.input_dir,
            args.output_dir,
            manifest_path=args.manifest,
        )
    except SyntheticExportError as error:
        print(f"ERROR: {error}")
        return 1

    total = manifest.total_synthetic_rows
    print(f"Exported {total} synthetic_demo rows into {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
