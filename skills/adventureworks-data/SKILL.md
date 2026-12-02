---
name: adventureworks-data
description: Preserves AdventureWorks OLTP provenance and prevents historical or synthetic records from being presented as live offers.
---

# Datos AdventureWorks para PymePilot

## Fuente seleccionada

Microsoft `sql-server-samples` es el origen upstream y publica sus muestras bajo MIT. Para un snapshot descargable fuera de SQL Server, usar la exportacion de AdventureWorks DemoDB que declara upstream commit `beaab06ef72831089ca80e5355d65e661fd19b26`; guardar manifiesto, SHA-256, fecha y enlace de descarga. La exportacion es derivada, no un dump original de Microsoft.

El port `lorint/AdventureWorks-for-Postgres` es una alternativa de conversion con diferencias de vistas; no sustituye la procedencia upstream.

## Tablas principales

`Production.Product`, `ProductCategory`, `ProductSubcategory`, `ProductInventory`, `Purchasing.Vendor`, `ProductVendor`, `PurchaseOrderDetail` enlazado a `PurchaseOrderHeader`, y `SalesOrderDetail` con sus tablas relacionadas de orden/moneda.

## Reglas no negociables

- Conservar IDs de origen y tipo de dato; comprobar referencias y filas huerfanas.
- Filtrar productos comercialmente pertinentes por categoria/subcategoria/nombre con reglas documentadas, no por coincidencia silenciosa.
- `ProductVendor` prueba asociacion producto-proveedor, no stock. Sus cantidades son limites de pedido.
- El proveedor de `PurchaseOrderDetail` se obtiene desde `PurchaseOrderHeader.VendorID`; la fila de detalle no registra ese campo.
- No usar `Production.Product.StandardCost` como costo real de compra.
- No asignar moneda por fila a importes de `ProductVendor`/`PurchaseOrderDetail` si no hay fuente; no convertir un valor de moneda desconocida.
- Proveedores ausentes se excluyen de ranking que exige relacion real. Complementos de demo incluyen `source=synthetic_demo`, moneda, fecha y vigencia claramente identificadas.
- Inventario AdventureWorks es propio de la empresa del dataset; no significa disponibilidad de proveedor actual.

## ETL reproducible

1. Descargar artefactos de tablas/manifest desde fuente fijada (`scripts/etl/adventureworks.py download`).
2. Verificar SHA-256 antes de leer (`scripts/etl/adventureworks.py verify`).
3. Normalizar nombres, IDs, moneda y tipos sin descartar columnas de linaje.
4. Construir CSV procesados (`scripts/etl/format_sheets.py`) y un reporte de conteos/filas invalidadas (`evidencias/etl-validation.json`).
5. Ejecutar validaciones de clave, categoria, producto-proveedor, pedidos, moneda y producto filtrado (`tests/unit/test_etl.py`, `tests/unit/test_sheet_formatter.py`).
6. Exportar ofertas sinteticas en un paso separado (`scripts/seed/export_synthetic_demo.py`); nunca mezclarlas sin `source`.
7. Preparar y verificar la importación a Google Sheets con `scripts/etl/import_sheets.py --dry-run`; el modo `--apply` exige destino configurado (`--spreadsheet-id`), `GOOGLE_SHEETS_ACCESS_TOKEN`, `--confirm-token` y autorización explícita.

## Evidencia

Conservar version upstream, revision exportadora, URLs, fecha de descarga, checksums, esquema usado, conteos, criterios de filtro y lista de productos sin proveedor. No guardar credenciales ni importaciones con datos de clientes reales.
