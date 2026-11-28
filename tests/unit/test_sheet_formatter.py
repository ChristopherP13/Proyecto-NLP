from __future__ import annotations

import csv
import io
from typing import TYPE_CHECKING
from zipfile import ZipFile

from scripts.etl.format_sheets import (
    SHEET_SCHEMAS,
    generate_formatted_sheets,
)

if TYPE_CHECKING:
    from pathlib import Path


def _csv_bytes(headers: list[str], rows: list[list[object]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8")


def _build_fixture_archive(archive_path: Path) -> None:
    files: dict[str, bytes] = {
        "data/csv/adventureworks.Production.ProductCategory.csv": _csv_bytes(
            ["ProductCategoryID", "Name"],
            [[1, "Bikes"], [3, "Clothing"], [4, "Accessories"]],
        ),
        "data/csv/adventureworks.Production.ProductSubcategory.csv": _csv_bytes(
            ["ProductSubcategoryID", "ProductCategoryID", "Name"],
            [
                [1, 1, "Mountain Bikes"],
                [18, 3, "Bib-Shorts"],
                [31, 4, "Helmets"],
                [33, 4, "Lights"],
            ],
        ),
        "data/csv/adventureworks.Production.Product.csv": _csv_bytes(
            [
                "ProductID",
                "ProductNumber",
                "Name",
                "Color",
                "Size",
                "Weight",
                "ProductLine",
                "StandardCost",
                "ListPrice",
                "ProductSubcategoryID",
            ],
            [
                [
                    701,
                    "BK-M100",
                    "Mountain-100",
                    "Black",
                    "M",
                    12.5,
                    "M",
                    1000,
                    1800,
                    1,
                ],
                [702, "HL-U509", "Sport-100 Helmet", "Red", "", "", "", 13, 34.99, 31],
                [703, "LT-200", "Front Light", "Silver", "", "", "", 10, 25.00, 33],
                [704, "CL-100", "Cycling Shorts", "Black", "L", "", "", 20, 45.00, 18],
            ],
        ),
        "data/csv/adventureworks.Production.ProductInventory.csv": _csv_bytes(
            ["ProductID", "LocationID", "Quantity"],
            [
                [701, 1, 5],
                [701, 2, 3],
                [701, 3, 2],
                [701, 5, 4],
                [701, 6, 1],
                [701, 4, 7],
                [702, 1, 12],
                [704, 1, 4],
            ],
        ),
        "data/csv/adventureworks.Purchasing.Vendor.csv": _csv_bytes(
            [
                "BusinessEntityID",
                "AccountNumber",
                "Name",
                "CreditRating",
                "PreferredVendorStatus",
                "ActiveFlag",
            ],
            [[1492, "ACME001", "Ciclo Proveedor", 1, 1, 1]],
        ),
        "data/csv/adventureworks.Purchasing.ProductVendor.csv": _csv_bytes(
            ["ProductID", "BusinessEntityID"],
            [[701, 1492]],
        ),
        "data/csv/adventureworks.Purchasing.PurchaseOrderHeader.csv": _csv_bytes(
            ["PurchaseOrderID", "VendorID"],
            [[10, 1492]],
        ),
        "data/csv/adventureworks.Purchasing.PurchaseOrderDetail.csv": _csv_bytes(
            ["PurchaseOrderID", "PurchaseOrderDetailID", "ProductID"],
            [[10, 1, 701]],
        ),
    }
    with ZipFile(archive_path, "w") as archive:
        for member, content in files.items():
            archive.writestr(member, content)


def test_generate_formatted_sheets_produces_all_12_tabs_and_provenance(
    tmp_path: Path,
) -> None:
    archive_path = tmp_path / "adventureworks.zip"
    _build_fixture_archive(archive_path)
    out_dir = tmp_path / "sheets"
    report_path = tmp_path / "etl-validation.json"

    summary = generate_formatted_sheets(archive_path, out_dir, report_path)

    assert summary.total_raw_products == 4
    assert summary.filtered_products == 3
    assert summary.excluded_products == 1
    assert summary.filtered_products_without_vendor == 2
    assert summary.orphan_inventory_rows == 0
    assert report_path.is_file()

    with (out_dir / "Inventory.csv").open("r", encoding="utf-8", newline="") as handle:
        inventory_rows = list(csv.DictReader(handle))
    mountain_bike_inventory = next(
        row for row in inventory_rows if row["product_id"] == "AW-701"
    )
    assert mountain_bike_inventory["location"] == "1,2,3,4,5,6"

    for tab_name, expected_headers in SHEET_SCHEMAS.items():
        csv_file = out_dir / f"{tab_name}.csv"
        assert csv_file.is_file()
        with csv_file.open("r", encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert tuple(rows[0]) == expected_headers
        if tab_name in {"QuoteDetails", "OrderDetails"}:
            assert "operation_id" in rows[0]

    with (out_dir / "Products.csv").open("r", encoding="utf-8", newline="") as handle:
        product_rows = list(csv.DictReader(handle))
    assert [r["product_id"] for r in product_rows] == ["AW-701", "AW-702", "AW-703"]
    assert all(r["source"] == "adventureworks_derived" for r in product_rows)
    assert all(r["status"] == "historical" for r in product_rows)

    with (out_dir / "SupplierOffers.csv").open(
        "r", encoding="utf-8", newline=""
    ) as handle:
        offer_rows = list(csv.DictReader(handle))
    assert len(offer_rows) == 4
    assert all(r["source"] == "synthetic_demo" for r in offer_rows)
    assert {r["source_currency"] for r in offer_rows} == {"COP", "USD"}
