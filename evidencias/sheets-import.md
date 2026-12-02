# Evidencia DAT-03: Separación de datos sintéticos e importación controlada a Google Sheets (`--dry-run`)

- **Fecha de verificación:** 2026-12-01 (`2026-12-02T01:32:55Z`)
- **Rama / HEAD base:** `feat/n8n-workflows` (`b30c430`)
- **Artefactos cubiertos:**
  - `scripts/seed/README.md`
  - `scripts/seed/export_synthetic_demo.py`
  - `scripts/etl/import_sheets.py`
  - `tests/unit/test_import_sheets.py`

> **Restricción operativa (`AGENTS.md` y `docs/LIMITACIONES.md`):** El modo `--apply` contra Google Sheets externo **NO se ejecutó** en esta sesión porque requiere autorización explícita de escritura masiva, identificador de hoja destino (`--spreadsheet-id`), token OAuth (`GOOGLE_SHEETS_ACCESS_TOKEN`) y confirmación explícita (`--confirm-token`). Toda la verificación de importación se realizó en modo `--dry-run` con `external_requests_sent = 0`, y las pruebas de `--apply` se ejecutaron offline contra un writer simulado en memoria (`_RecordingWriter`).

---

## 1. Controles de calidad estática y pruebas unitarias

Comandos ejecutados con el entorno sincronizado offline (`.venv` vía `./.tools/uv run ...`):

| Comando | Código de salida | Salida real observada |
|---|---|---|
| `./.tools/uv run ruff check scripts/seed/ scripts/etl/import_sheets.py tests/unit/test_import_sheets.py` | `0` | `All checks passed!` |
| `./.tools/uv run ruff format --check scripts/seed/ scripts/etl/import_sheets.py tests/unit/test_import_sheets.py` | `0` | `4 files already formatted` |
| `./.tools/uv run basedpyright scripts/seed/ scripts/etl/import_sheets.py tests/unit/test_import_sheets.py` | `0` | `0 errors, 0 warnings, 0 notes` |
| `./.tools/uv run pytest tests/unit/test_import_sheets.py -q` | `0` | `11 passed in 0.26s` |

### Detalle de `tests/unit/test_import_sheets.py` (`./.tools/uv run pytest tests/unit/test_import_sheets.py -v`)

- Entorno observado: `Python 3.14.10`, `pytest-9.2.0`, `11 passed in 0.26s`:
  - `test_import_schemas_match_formatter_exactly` (`PASSED`)
  - `test_dry_run_separates_historical_and_synthetic_datasets` (`PASSED`)
  - `test_apply_requires_spreadsheet_id_and_matching_confirmation_token` (`PASSED`)
  - `test_import_rejects_missing_provenance_currency_or_invalid_dates[source-unverified_source-provenance source]` (`PASSED`)
  - `test_import_rejects_missing_provenance_currency_or_invalid_dates[source_currency--source_currency]` (`PASSED`)
  - `test_import_rejects_missing_provenance_currency_or_invalid_dates[unit_cost-0-must be > 0]` (`PASSED`)
  - `test_import_rejects_missing_provenance_currency_or_invalid_dates[valid_to-2025-01-01-valid_from]` (`PASSED`)
  - `test_import_rejects_header_mismatch` (`PASSED`)
  - `test_export_synthetic_demo_separates_rows_and_writes_manifest` (`PASSED`)
  - `test_export_synthetic_demo_rejects_unknown_source` (`PASSED`)
  - `test_cli_entrypoints_run_cleanly` (`PASSED`)

---

## 2. Exportación aislada de `synthetic_demo`

- **Comando ejecutado:**
  ```bash
  ./.tools/uv run python scripts/seed/export_synthetic_demo.py --input-dir data/processed/sheets --output-dir output/synthetic_demo
  ```
- **Código de salida:** `0`
- **Salida real observada:**
  ```text
  Exported 7 synthetic_demo rows into output/synthetic_demo
  ```
- **Manifiesto generado (`output/synthetic_demo/synthetic-manifest.json`):**
  - `source_label`: `synthetic_demo`
  - `total_synthetic_rows`: `7`
  - `Suppliers`: `row_count = 2`, `excluded_historical_rows = 104`, `sha256 = ade5b87b231d60398bc09f5c2b4ccc0b1d50e9f089859e57d66d59047eaca4e2`
  - `SupplierOffers`: `row_count = 4`, `excluded_historical_rows = 0`, `sha256 = b41db419061cc206c7df199dffc0d5c69fa498fb3b8700bc3acc2af32288e0e7`
  - `CommercialPolicies`: `row_count = 1`, `excluded_historical_rows = 0`, `sha256 = 24144da83a4a3e2433b9914707b65193037ceca5aea6dd302d3d0e81454b9336`

---

## 3. Planes deterministas `--dry-run` (`scripts/etl/import_sheets.py`)

### Resumen por dataset (`external_requests_sent = 0` en los 3 casos)

| Dataset | Comando | `total_selected_rows` | `external_requests_sent` | `plan_sha256` | `confirm_token` |
|---|---|---|---|---|---|
| `historical` | `./.tools/uv run python scripts/etl/import_sheets.py --dry-run --dataset historical` | `552` | `0` | `33555240ad390dcc0bdc839f5ac4720a1fb3ea699844291eb322c0b0687143e7` | `APPLY:historical:33555240ad39` |
| `synthetic` | `./.tools/uv run python scripts/etl/import_sheets.py --dry-run --dataset synthetic` | `7` | `0` | `293081e3a94d7a3baff4ced5a32cca548c7d3a6b908a9de102f2886d22c3d94b` | `APPLY:synthetic:293081e3a94d` |
| `all` | `./.tools/uv run python scripts/etl/import_sheets.py --dry-run --dataset all` | `559` | `0` | `ac23cb4f7e415e8bfcffde383d6df04f19d41b929ad157c3370e4a41f4027454` | `APPLY:all:ac23cb4f7e41` |

### Conteos por pestaña y procedencia

#### 3.1 `--dataset historical`

| Pestaña | `selected_rows` | `skipped_other_dataset_rows` | `provenance_counts` | `currencies_present` | `historical_unspecified_currency_rows` |
|---|---:|---:|---|---|---:|
| `Products` | 260 | 0 | `{"adventureworks_derived": 260}` | `[]` | 260 |
| `Suppliers` | 104 | 2 | `{"adventureworks_original": 104}` | `[]` | 104 |
| `SupplierOffers` | 0 | 4 | `{}` | `[]` | 0 |
| `Inventory` | 188 | 0 | `{"adventureworks_original": 188}` | `[]` | 0 |
| `CommercialPolicies` | 0 | 1 | `{}` | `[]` | 0 |
| `Customers`, `Quotes`, `QuoteDetails`, `Orders`, `OrderDetails`, `OrderStatusHistory`, `Audit` | 0 | 0 | `{}` | `[]` | 0 |

#### 3.2 `--dataset synthetic`

| Pestaña | `selected_rows` | `skipped_other_dataset_rows` | `provenance_counts` | `currencies_present` | `historical_unspecified_currency_rows` |
|---|---:|---:|---|---|---:|
| `Products` | 0 | 260 | `{}` | `[]` | 0 |
| `Suppliers` | 2 | 104 | `{"synthetic_demo": 2}` | `["COP", "USD"]` | 0 |
| `SupplierOffers` | 4 | 0 | `{"synthetic_demo": 4}` | `["COP", "USD"]` | 0 |
| `Inventory` | 0 | 188 | `{}` | `[]` | 0 |
| `CommercialPolicies` | 1 | 0 | `{"synthetic_demo": 1}` | `["COP"]` | 0 |
| `Customers`, `Quotes`, `QuoteDetails`, `Orders`, `OrderDetails`, `OrderStatusHistory`, `Audit` | 0 | 0 | `{}` | `[]` | 0 |

#### 3.3 `--dataset all`

| Pestaña | `selected_rows` | `skipped_other_dataset_rows` | `provenance_counts` | `currencies_present` | `historical_unspecified_currency_rows` |
|---|---:|---:|---|---|---:|
| `Products` | 260 | 0 | `{"adventureworks_derived": 260}` | `[]` | 260 |
| `Suppliers` | 106 | 0 | `{"adventureworks_original": 104, "synthetic_demo": 2}` | `["COP", "USD"]` | 104 |
| `SupplierOffers` | 4 | 0 | `{"synthetic_demo": 4}` | `["COP", "USD"]` | 0 |
| `Inventory` | 188 | 0 | `{"adventureworks_original": 188}` | `[]` | 0 |
| `CommercialPolicies` | 1 | 0 | `{"synthetic_demo": 1}` | `["COP"]` | 0 |
| `Customers`, `Quotes`, `QuoteDetails`, `Orders`, `OrderDetails`, `OrderStatusHistory`, `Audit` | 0 | 0 | `{}` | `[]` | 0 |

---

## 4. Cumplimiento y estado externo

- **Separación de procedencia:** Los registros históricos (`adventureworks_original`, `adventureworks_derived`) conservan `historical_unspecified_currency_rows` sin moneda inventada (`260` en `Products` y `104` en `Suppliers`). Los registros `synthetic_demo` (`2` proveedores, `4` ofertas y `1` política comercial) validan moneda explícita (`COP` / `USD`), montos positivos (`Decimal`) y ventana `valid_from <= valid_to`.
- **Estado de `--apply` externo:** **No ejecutado.** Requiere autorización explícita de escritura masiva hacia Google Sheets externo junto con `--spreadsheet-id`, `GOOGLE_SHEETS_ACCESS_TOKEN` y el `--confirm-token` del plan correspondiente.
