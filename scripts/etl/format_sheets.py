#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = ["duckdb==2.0.1"]
# ///

# ─── How to run ───
# 1. Install pinned uv and sync: bash scripts/setup/bootstrap_uv.sh && make sync
# 2. Download raw snapshot:
#      ./.tools/uv run --script scripts/etl/adventureworks.py download
# 3. Generate formatted Google Sheet CSVs and validation report:
#      ./.tools/uv run python scripts/etl/format_sheets.py
# ──────────────────

"""Transform AdventureWorks snapshot and export formatted CSVs for Google Sheets."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zipfile import ZipFile

import duckdb

ALLOWED_CATEGORY_IDS: Final[tuple[int, ...]] = (1, 2, 4)
MIN_DEMO_PRODUCTS: Final[int] = 3
CATEGORY_COL_INDEX: Final[int] = 4
CATEGORY_ES: Final[dict[str, str]] = {
    "Bikes": "Bicicletas",
    "Components": "Repuestos y Componentes",
    "Accessories": "Accesorios",
}
SELECTED_CSVS: Final[tuple[str, ...]] = (
    "data/csv/adventureworks.Production.Product.csv",
    "data/csv/adventureworks.Production.ProductCategory.csv",
    "data/csv/adventureworks.Production.ProductSubcategory.csv",
    "data/csv/adventureworks.Production.ProductInventory.csv",
    "data/csv/adventureworks.Purchasing.ProductVendor.csv",
    "data/csv/adventureworks.Purchasing.Vendor.csv",
    "data/csv/adventureworks.Purchasing.PurchaseOrderHeader.csv",
    "data/csv/adventureworks.Purchasing.PurchaseOrderDetail.csv",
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
        *("source_record_id", "operation_id"),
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
        *("currency_code", "operation_id"),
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


@dataclass(frozen=True, slots=True)
class ValidationSummary:
    """Counts and integrity checks from transforming the AdventureWorks snapshot."""

    total_raw_products: int
    filtered_products: int
    excluded_products: int
    filtered_products_without_vendor: int
    total_vendors: int
    total_inventory_rows: int
    orphan_inventory_rows: int
    orphan_product_vendor_rows: int
    orphan_purchase_detail_rows: int
    synthetic_suppliers_added: int
    synthetic_offers_added: int


def _extract_selected_csvs(archive_path: Path, target_dir: Path) -> dict[str, str]:
    """Extract only allowed AdventureWorks CSVs (never Person/PII tables)."""
    extracted: dict[str, str] = {}
    with ZipFile(archive_path) as archive:
        for member in SELECTED_CSVS:
            filename = Path(member).name
            dest = target_dir / filename
            _ = dest.write_bytes(archive.read(member))
            extracted[filename] = str(dest)
    return extracted


def _query_csv_rows(
    connection: duckdb.DuckDBPyConnection,
    query: str,
) -> list[list[str]]:
    """Execute a DuckDB SQL query and read results as typed strings via CSV."""
    with tempfile.NamedTemporaryFile(suffix=".csv") as tmp_file:
        out_path = Path(tmp_file.name)
        _ = connection.sql(query).write_csv(str(out_path), header=False)
        with out_path.open("r", encoding="utf-8", newline="") as handle:
            return list(csv.reader(handle))


def _scalar_int(connection: duckdb.DuckDBPyConnection, query: str) -> int:
    """Run a scalar integer SQL query via DuckDB."""
    rows = _query_csv_rows(connection, query)
    if not rows or not rows[0]:
        return 0
    return int(rows[0][0])


def _write_csv(
    path: Path,
    headers: tuple[str, ...],
    rows: list[tuple[str, ...]],
) -> None:
    """Write a UTF-8 CSV file with exact headers and empty strings for nulls."""
    _ = path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(headers)
        writer.writerows(rows)


def _build_synthetic_suppliers() -> list[tuple[str, ...]]:
    """Build clearly labeled synthetic demo suppliers for COP and USD offers."""
    return [
        (
            "SUP-DEMO-01",
            "Distribuidora Andina Demo (Sintético)",
            "CO",
            "COP",
            "active",
            "ventas-andina-demo@example.invalid",
            "synthetic_demo",
            '{"payment_terms":"contado","note":"Oferta sintetica de demostracion"}',
            "synthetic_demo",
            "",
        ),
        (
            "SUP-DEMO-02",
            "Importadora Pacifico Demo (Sintético)",
            "US",
            "USD",
            "active",
            "ventas-pacifico-demo@example.invalid",
            "synthetic_demo",
            '{"payment_terms":"30_dias","note":"Oferta sintetica de demostracion"}',
            "synthetic_demo",
            "",
        ),
    ]


def _build_synthetic_offers(
    filtered_product_ids: list[str],
) -> list[tuple[str, ...]]:
    """Create labeled synthetic demo offers tied to real filtered product IDs."""
    if len(filtered_product_ids) < MIN_DEMO_PRODUCTS:
        return []
    p1, p2, p3 = (
        filtered_product_ids[0],
        filtered_product_ids[1],
        filtered_product_ids[2],
    )
    return [
        (
            "OFF-DEMO-001",
            "SUP-DEMO-01",
            p1,
            "1850000",
            "COP",
            "active",
            "1",
            "20",
            "3",
            "12",
            "15",
            "synthetic_demo",
            "2026-11-26",
            "2026-01-01",
            "2027-12-31",
            "synthetic_demo",
            "",
        ),
        (
            "OFF-DEMO-002",
            "SUP-DEMO-02",
            p1,
            "440.00",
            "USD",
            "active",
            "1",
            "15",
            "7",
            "24",
            "10",
            "synthetic_demo",
            "2026-11-26",
            "2026-01-01",
            "2027-12-31",
            "synthetic_demo",
            "",
        ),
        (
            "OFF-DEMO-003",
            "SUP-DEMO-01",
            p2,
            "120000",
            "COP",
            "active",
            "1",
            "50",
            "2",
            "6",
            "30",
            "synthetic_demo",
            "2026-11-26",
            "2026-01-01",
            "2027-12-31",
            "synthetic_demo",
            "",
        ),
        (
            "OFF-DEMO-004",
            "SUP-DEMO-02",
            p3,
            "45.00",
            "USD",
            "active",
            "2",
            "40",
            "5",
            "12",
            "25",
            "synthetic_demo",
            "2026-11-26",
            "2026-01-01",
            "2027-12-31",
            "synthetic_demo",
            "",
        ),
    ]


def _build_default_policy() -> list[tuple[str, ...]]:
    """Build explicit synthetic commercial policy parameters for demo runs."""
    return [
        (
            "POL-DEMO-01",
            "0.20",
            "0.10",
            "35000",
            "COP",
            "before_tax",
            "60",
            '{"price":0.5,"lead_days":0.3,"warranty":0.2}',
            "require_sufficient_stock",
            "2026-01-01T00:00:00Z",
            "2027-12-31T23:59:59Z",
            "synthetic_demo",
        )
    ]


def _load_duckdb_tables(
    conn: duckdb.DuckDBPyConnection,
    csv_paths: dict[str, str],
) -> None:
    """Load selected AdventureWorks CSVs into DuckDB views."""
    table_map = {
        "raw_product": "adventureworks.Production.Product.csv",
        "raw_category": "adventureworks.Production.ProductCategory.csv",
        "raw_subcategory": "adventureworks.Production.ProductSubcategory.csv",
        "raw_inventory": "adventureworks.Production.ProductInventory.csv",
        "raw_product_vendor": "adventureworks.Purchasing.ProductVendor.csv",
        "raw_vendor": "adventureworks.Purchasing.Vendor.csv",
        "raw_po_header": "adventureworks.Purchasing.PurchaseOrderHeader.csv",
        "raw_po_detail": "adventureworks.Purchasing.PurchaseOrderDetail.csv",
    }
    for view_name, filename in table_map.items():
        _ = conn.read_csv(csv_paths[filename], header=True).create_view(view_name)


def _compute_validation_summary(
    conn: duckdb.DuckDBPyConnection,
    synthetic_suppliers: int,
    synthetic_offers: int,
) -> ValidationSummary:
    """Compute counts and referential-integrity metrics on AdventureWorks data."""
    total_raw = _scalar_int(conn, "SELECT COUNT(*) FROM raw_product")
    filtered = _scalar_int(
        conn,
        """
        SELECT COUNT(*)
        FROM raw_product p
        JOIN raw_subcategory s ON p.ProductSubcategoryID = s.ProductSubcategoryID
        JOIN raw_category c ON s.ProductCategoryID = c.ProductCategoryID
        WHERE c.ProductCategoryID IN (1, 2, 4)
        """,
    )
    no_vendor = _scalar_int(
        conn,
        """
        SELECT COUNT(*)
        FROM raw_product p
        JOIN raw_subcategory s ON p.ProductSubcategoryID = s.ProductSubcategoryID
        JOIN raw_category c ON s.ProductCategoryID = c.ProductCategoryID
        WHERE c.ProductCategoryID IN (1, 2, 4)
          AND NOT EXISTS (
            SELECT 1 FROM raw_product_vendor pv WHERE pv.ProductID = p.ProductID
          )
        """,
    )
    total_vendors = _scalar_int(conn, "SELECT COUNT(*) FROM raw_vendor")
    total_inv = _scalar_int(
        conn,
        """
        SELECT COUNT(*)
        FROM (
            SELECT i.ProductID
            FROM raw_inventory i
            JOIN raw_product p ON i.ProductID = p.ProductID
            JOIN raw_subcategory s ON p.ProductSubcategoryID = s.ProductSubcategoryID
            WHERE s.ProductCategoryID IN (1, 2, 4)
            GROUP BY i.ProductID
        )
        """,
    )
    orphan_inv = _scalar_int(
        conn,
        """
        SELECT COUNT(*) FROM raw_inventory i
        WHERE NOT EXISTS (SELECT 1 FROM raw_product p WHERE p.ProductID = i.ProductID)
        """,
    )
    orphan_pv = _scalar_int(
        conn,
        """
        SELECT COUNT(*) FROM raw_product_vendor pv
        WHERE NOT EXISTS (SELECT 1 FROM raw_product p WHERE p.ProductID = pv.ProductID)
           OR NOT EXISTS (
             SELECT 1 FROM raw_vendor v WHERE v.BusinessEntityID = pv.BusinessEntityID
           )
        """,
    )
    orphan_pod = _scalar_int(
        conn,
        """
        SELECT COUNT(*) FROM raw_po_detail d
        WHERE NOT EXISTS (
            SELECT 1 FROM raw_po_header h WHERE h.PurchaseOrderID = d.PurchaseOrderID
        ) OR NOT EXISTS (
            SELECT 1 FROM raw_product p WHERE p.ProductID = d.ProductID
        )
        """,
    )
    return ValidationSummary(
        total_raw_products=total_raw,
        filtered_products=filtered,
        excluded_products=total_raw - filtered,
        filtered_products_without_vendor=no_vendor,
        total_vendors=total_vendors,
        total_inventory_rows=total_inv,
        orphan_inventory_rows=orphan_inv,
        orphan_product_vendor_rows=orphan_pv,
        orphan_purchase_detail_rows=orphan_pod,
        synthetic_suppliers_added=synthetic_suppliers,
        synthetic_offers_added=synthetic_offers,
    )


def generate_formatted_sheets(
    archive_path: Path,
    output_dir: Path,
    report_path: Path | None = None,
) -> ValidationSummary:
    """Generate the 12 formatted Google Sheet CSVs and optional validation JSON."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        csv_paths = _extract_selected_csvs(archive_path, Path(tmp_dir))
        conn = duckdb.connect(database=":memory:")
        try:
            _load_duckdb_tables(conn, csv_paths)
            product_rows_raw = _query_csv_rows(
                conn,
                """
                SELECT
                    'AW-' || CAST(p.ProductID AS VARCHAR) AS product_id,
                    COALESCE(p.ProductNumber, '') AS sku,
                    p.Name AS nombre_original,
                    p.Name AS nombre_espanol,
                    c.Name AS categoria,
                    s.Name AS subcategoria,
                    '' AS marca,
                    'Catalogo historico AdventureWorks ('
                    || c.Name || ' / ' || s.Name || ')' AS descripcion,
                    json_object(
                        'color', p.Color,
                        'size', p.Size,
                        'weight', p.Weight,
                        'product_line', p.ProductLine
                    ) AS especificaciones_json,
                    CAST(p.StandardCost AS VARCHAR) AS reference_cost,
                    CAST(p.ListPrice AS VARCHAR) AS reference_price,
                    '' AS currency_code,
                    'historical' AS status,
                    'adventureworks_derived' AS source,
                    CAST(p.ProductID AS VARCHAR) AS source_record_id
                FROM raw_product p
                JOIN raw_subcategory s
                    ON p.ProductSubcategoryID = s.ProductSubcategoryID
                JOIN raw_category c
                    ON s.ProductCategoryID = c.ProductCategoryID
                WHERE c.ProductCategoryID IN (1, 2, 4)
                ORDER BY c.ProductCategoryID, p.ProductID
                """,
            )

            product_rows: list[tuple[str, ...]] = []
            filtered_ids: list[str] = []
            for raw in product_rows_raw:
                cat_en = raw[CATEGORY_COL_INDEX]
                cat_es = CATEGORY_ES.get(cat_en, cat_en)
                row = tuple(
                    cat_es if idx == CATEGORY_COL_INDEX else val
                    for idx, val in enumerate(raw)
                )
                product_rows.append(row)
                filtered_ids.append(row[0])

            vendor_rows_raw = _query_csv_rows(
                conn,
                """
                SELECT
                    'AW-SUP-' || CAST(BusinessEntityID AS VARCHAR) AS supplier_id,
                    Name AS nombre,
                    '' AS pais,
                    '' AS currency_code,
                    'historical' AS status,
                    '' AS contacto,
                    '' AS contact_source,
                    json_object(
                        'account_number', AccountNumber,
                        'credit_rating', CreditRating,
                        'preferred', PreferredVendorStatus,
                        'active_flag', ActiveFlag
                    ) AS condiciones_json,
                    'adventureworks_original' AS source,
                    CAST(BusinessEntityID AS VARCHAR) AS source_record_id
                FROM raw_vendor
                ORDER BY BusinessEntityID
                """,
            )
            supplier_rows = [
                tuple(row) for row in vendor_rows_raw
            ] + _build_synthetic_suppliers()

            inventory_rows_raw = _query_csv_rows(
                conn,
                """
                SELECT
                    'AW-' || CAST(i.ProductID AS VARCHAR) AS product_id,
                    CAST(SUM(i.Quantity) AS VARCHAR) AS quantity,
                    LIST_STRING_AGG(LIST_SORT(LIST_DISTINCT(LIST(LocationID)))) AS loc,
                    'historical' AS status,
                    '2026-11-26T00:00:00Z' AS updated_at,
                    'adventureworks_original' AS source
                FROM raw_inventory i
                JOIN raw_product p ON i.ProductID = p.ProductID
                JOIN raw_subcategory s
                    ON p.ProductSubcategoryID = s.ProductSubcategoryID
                WHERE s.ProductCategoryID IN (1, 2, 4)
                GROUP BY i.ProductID
                ORDER BY i.ProductID
                """,
            )
            inventory_rows = [tuple(row) for row in inventory_rows_raw]

            synthetic_offers = _build_synthetic_offers(filtered_ids)
            summary = _compute_validation_summary(
                conn,
                synthetic_suppliers=len(_build_synthetic_suppliers()),
                synthetic_offers=len(synthetic_offers),
            )
        finally:
            conn.close()

    populated_rows: dict[str, list[tuple[str, ...]]] = {
        "Products": product_rows,
        "Suppliers": supplier_rows,
        "SupplierOffers": synthetic_offers,
        "Inventory": inventory_rows,
        "CommercialPolicies": _build_default_policy(),
    }

    for tab_name, headers in SHEET_SCHEMAS.items():
        _write_csv(
            output_dir / f"{tab_name}.csv",
            headers,
            populated_rows.get(tab_name, []),
        )

    if report_path is not None:
        _ = report_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "archive_path": str(archive_path),
            "output_dir": str(output_dir),
            "tabs_generated": list(SHEET_SCHEMAS.keys()),
            "counts": {
                "total_raw_products": summary.total_raw_products,
                "filtered_products": summary.filtered_products,
                "excluded_products": summary.excluded_products,
                "filtered_products_without_vendor": (
                    summary.filtered_products_without_vendor
                ),
                "total_vendors": summary.total_vendors,
                "total_inventory_rows": summary.total_inventory_rows,
                "orphan_inventory_rows": summary.orphan_inventory_rows,
                "orphan_product_vendor_rows": summary.orphan_product_vendor_rows,
                "orphan_purchase_detail_rows": summary.orphan_purchase_detail_rows,
                "synthetic_suppliers_added": summary.synthetic_suppliers_added,
                "synthetic_offers_added": summary.synthetic_offers_added,
            },
            "notes": (
                "AdventureWorks rows are historical; StandardCost is not an "
                "acquisition cost and ProductVendor limits are not stock."
            ),
        }
        _ = report_path.write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )

    return summary


class FormatterArguments(argparse.Namespace):
    """Typed CLI arguments for sheet CSV formatting."""

    archive: Path
    output: Path
    report: Path

    def __init__(self, repo_root: Path) -> None:
        """Initialize default input archive, CSV output directory, and report path."""
        super().__init__()
        self.archive = repo_root / "data/raw/adventureworks.zip"
        self.output = repo_root / "data/processed/sheets"
        self.report = repo_root / "evidencias/etl-validation.json"


def main() -> int:
    """CLI entrypoint for AdventureWorks transformation and Google Sheet CSV export."""
    repo_root = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(description=__doc__)
    _ = parser.add_argument("--archive", type=Path)
    _ = parser.add_argument("--output", type=Path)
    _ = parser.add_argument("--report", type=Path)
    arguments = FormatterArguments(repo_root)
    _ = parser.parse_args(namespace=arguments)

    if not arguments.archive.is_file():
        print(f"ERROR: missing archive: {arguments.archive}")
        return 1

    summary = generate_formatted_sheets(
        arguments.archive,
        arguments.output,
        arguments.report,
    )
    count = len(SHEET_SCHEMAS)
    stats = (
        f"({summary.filtered_products} products, "
        f"{summary.total_vendors} historical vendors, "
        f"{summary.synthetic_offers_added} synthetic demo offers)."
    )
    print(f"Generated {count} formatted sheet CSVs in {arguments.output} {stats}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
