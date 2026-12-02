# Datos sintéticos de demostración (`scripts/seed/`)

Este directorio separa los registros **`synthetic_demo`** (proveedores, ofertas activas de prueba y políticas comerciales) del catálogo histórico de **AdventureWorks OLTP** (`adventureworks_original` / `adventureworks_derived`).

## Reglas obligatorias

- Toda fila sintética conserva `source=synthetic_demo`, moneda explícita (`COP` o `USD`), `unit_cost > 0` y vigencia (`valid_from <= valid_to`).
- Nunca mezclar filas históricas de AdventureWorks dentro del paquete sintético.
- Para exportar y validar únicamente los registros sintéticos desde `data/processed/sheets/`:

```bash
./.tools/uv run --script scripts/seed/export_synthetic_demo.py \
  --input-dir data/processed/sheets \
  --output-dir output/synthetic_demo
```

- Para preparar una importación controlada a Google Sheets (sin escrituras externas por defecto):

```bash
./.tools/uv run --script scripts/etl/import_sheets.py --dry-run --dataset synthetic
```
