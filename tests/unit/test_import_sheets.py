from __future__ import annotations

import csv
import shutil
from pathlib import Path

import pytest
from scripts.etl.format_sheets import SHEET_SCHEMAS as FORMAT_SHEET_SCHEMAS
from scripts.etl.import_sheets import (
    SHEET_SCHEMAS,
    ApplyOptions,
    SheetImportError,
    TabWriteBatch,
    build_import_plan,
    execute_import,
)
from scripts.etl.import_sheets import (
    main as import_main,
)
from scripts.seed.export_synthetic_demo import (
    SyntheticExportError,
    export_synthetic_demo,
)
from scripts.seed.export_synthetic_demo import (
    main as seed_main,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_SHEETS = REPO_ROOT / "data" / "processed" / "sheets"


class _RecordingWriter:
    calls: list[tuple[str, TabWriteBatch]]

    def __init__(self) -> None:
        self.calls = []

    def write_tab(self, spreadsheet_id: str, batch: TabWriteBatch) -> None:
        self.calls.append((spreadsheet_id, batch))


def _copy_processed_sheets(target_dir: Path) -> Path:
    _ = shutil.copytree(PROCESSED_SHEETS, target_dir)
    return target_dir


def test_import_schemas_match_formatter_exactly() -> None:
    assert SHEET_SCHEMAS == FORMAT_SHEET_SCHEMAS


def test_dry_run_separates_historical_and_synthetic_datasets() -> None:
    historical_plan, _ = build_import_plan(PROCESSED_SHEETS, "historical")
    synthetic_plan, _ = build_import_plan(PROCESSED_SHEETS, "synthetic")
    all_plan, _ = build_import_plan(PROCESSED_SHEETS, "all")

    assert historical_plan.external_requests_sent == 0
    assert synthetic_plan.external_requests_sent == 0
    assert all_plan.external_requests_sent == 0

    hist_tabs = {tab.tab_name: tab for tab in historical_plan.tabs}
    synth_tabs = {tab.tab_name: tab for tab in synthetic_plan.tabs}

    assert hist_tabs["Products"].selected_rows == 260
    assert hist_tabs["Products"].historical_unspecified_currency_rows == 260
    assert hist_tabs["Suppliers"].selected_rows == 104
    assert hist_tabs["Suppliers"].skipped_other_dataset_rows == 2
    assert hist_tabs["SupplierOffers"].selected_rows == 0
    assert hist_tabs["SupplierOffers"].skipped_other_dataset_rows == 4
    assert hist_tabs["Inventory"].selected_rows == 188
    assert hist_tabs["CommercialPolicies"].selected_rows == 0
    assert hist_tabs["CommercialPolicies"].skipped_other_dataset_rows == 1

    assert synth_tabs["Products"].selected_rows == 0
    assert synth_tabs["Products"].skipped_other_dataset_rows == 260
    assert synth_tabs["Suppliers"].selected_rows == 2
    assert synth_tabs["Suppliers"].skipped_other_dataset_rows == 104
    assert synth_tabs["SupplierOffers"].selected_rows == 4
    assert synth_tabs["SupplierOffers"].currencies_present == ("COP", "USD")
    assert synth_tabs["Inventory"].selected_rows == 0
    assert synth_tabs["CommercialPolicies"].selected_rows == 1
    assert (
        historical_plan.total_selected_rows + synthetic_plan.total_selected_rows
        == all_plan.total_selected_rows
    )


def test_apply_requires_spreadsheet_id_and_matching_confirmation_token() -> None:
    writer = _RecordingWriter()
    plan, _ = build_import_plan(PROCESSED_SHEETS, "synthetic")

    with pytest.raises(SheetImportError, match="spreadsheet-id"):
        _ = execute_import(
            PROCESSED_SHEETS,
            dataset="synthetic",
            apply=True,
            options=ApplyOptions(confirm_token=plan.confirm_token),
            writer=writer,
        )
    assert writer.calls == []

    with pytest.raises(SheetImportError, match="confirm-token"):
        _ = execute_import(
            PROCESSED_SHEETS,
            dataset="synthetic",
            apply=True,
            options=ApplyOptions(spreadsheet_id="SHEET-SANDBOX-1"),
            writer=writer,
        )
    assert writer.calls == []

    mismatched_token = f"{plan.confirm_token}-mismatch"
    with pytest.raises(SheetImportError, match="Invalid --confirm-token"):
        _ = execute_import(
            PROCESSED_SHEETS,
            dataset="synthetic",
            apply=True,
            options=ApplyOptions(
                spreadsheet_id="SHEET-SANDBOX-1",
                confirm_token=mismatched_token,
            ),
            writer=writer,
        )
    assert writer.calls == []

    applied = execute_import(
        PROCESSED_SHEETS,
        dataset="synthetic",
        apply=True,
        options=ApplyOptions(
            spreadsheet_id="SHEET-SANDBOX-1",
            confirm_token=plan.confirm_token,
        ),
        writer=writer,
    )
    assert applied.mode == "apply"
    assert applied.external_requests_sent == 3
    assert [batch.tab_name for _, batch in writer.calls] == [
        "Suppliers",
        "SupplierOffers",
        "CommercialPolicies",
    ]


@pytest.mark.parametrize(
    ("field", "value", "expected_error"),
    [
        ("source", "unverified_source", "provenance source"),
        ("source_currency", "", "source_currency"),
        ("unit_cost", "0", "must be > 0"),
        ("valid_to", "2025-01-01", "valid_from"),
    ],
)
def test_import_rejects_missing_provenance_currency_or_invalid_dates(
    tmp_path: Path,
    field: str,
    value: str,
    expected_error: str,
) -> None:
    sheet_dir = _copy_processed_sheets(tmp_path / "sheets")
    offers_csv = sheet_dir / "SupplierOffers.csv"
    with offers_csv.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        headers = list(reader.fieldnames)
        rows = list(reader)
    rows[0][field] = value
    with offers_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(SheetImportError, match=expected_error):
        _ = build_import_plan(sheet_dir, "synthetic")


def test_import_rejects_header_mismatch(tmp_path: Path) -> None:
    sheet_dir = _copy_processed_sheets(tmp_path / "sheets")
    products_csv = sheet_dir / "Products.csv"
    content = products_csv.read_text(encoding="utf-8")
    _ = products_csv.write_text(
        content.replace("source_record_id", "wrong_col", 1),
        encoding="utf-8",
    )

    with pytest.raises(SheetImportError, match="Header mismatch"):
        _ = build_import_plan(sheet_dir, "historical")


def test_export_synthetic_demo_separates_rows_and_writes_manifest(
    tmp_path: Path,
) -> None:
    out_dir = tmp_path / "synthetic"
    manifest = export_synthetic_demo(PROCESSED_SHEETS, out_dir)

    assert manifest.source_label == "synthetic_demo"
    assert manifest.total_synthetic_rows == 7
    tabs = {tab.tab_name: tab for tab in manifest.tabs}
    assert tabs["Suppliers"].row_count == 2
    assert tabs["Suppliers"].excluded_historical_rows == 104
    assert tabs["SupplierOffers"].row_count == 4
    assert tabs["CommercialPolicies"].row_count == 1
    assert (out_dir / "synthetic-manifest.json").is_file()

    with (out_dir / "Suppliers.csv").open("r", encoding="utf-8", newline="") as handle:
        exported_suppliers = list(csv.DictReader(handle))
    assert len(exported_suppliers) == 2
    assert all(row["source"] == "synthetic_demo" for row in exported_suppliers)


def test_export_synthetic_demo_rejects_unknown_source(tmp_path: Path) -> None:
    sheet_dir = _copy_processed_sheets(tmp_path / "sheets")
    offers_csv = sheet_dir / "SupplierOffers.csv"
    with offers_csv.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None
        headers = list(reader.fieldnames)
        rows = list(reader)
    rows[0]["source"] = "mystery_source"
    with offers_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=headers, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    with pytest.raises(SyntheticExportError, match="unsupported source"):
        _ = export_synthetic_demo(sheet_dir, tmp_path / "out")


def test_cli_entrypoints_run_cleanly(tmp_path: Path) -> None:
    report_file = tmp_path / "plan.json"
    assert (
        import_main(
            [
                "--input-dir",
                str(PROCESSED_SHEETS),
                "--dry-run",
                "--dataset",
                "historical",
                "--report",
                str(report_file),
            ]
        )
        == 0
    )
    assert report_file.is_file()
    assert (
        seed_main(
            [
                "--input-dir",
                str(PROCESSED_SHEETS),
                "--output-dir",
                str(tmp_path / "seed_out"),
            ]
        )
        == 0
    )
    assert (
        import_main(
            [
                "--input-dir",
                str(PROCESSED_SHEETS),
                "--apply",
                "--dataset",
                "synthetic",
            ]
        )
        == 1
    )
