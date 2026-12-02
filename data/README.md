# Datos AdventureWorks

El snapshot seleccionado es el bundle `demodb-research-snapshot/v2` de DemoDB. El manifiesto oficial es `https://demodb.dev/research-snapshots/adventureworks.manifest.json`, observado el 2026-11-26 con SHA-256 `c48b8386f63c6d935926921d28a2105da1f03805c16f32e13959a89bc1a23c4d`. El ZIP ensamblado mide 92,613,359 bytes y su SHA-256 es `4500e5223c3784f3bee90b69a085e746a48d46373d77c931fb1f0ee52b30f800`; los cinco hashes de parte se fijan en `scripts/etl/adventureworks.py`.

La procedencia distingue el commit Microsoft `beaab06ef72831089ca80e5355d65e661fd19b26` del commit del conversor DemoDB `7b718b80513e9f9afa158d4f69183f73b3ed4c8b`. El manifest declara datos MIT, metadata semantica CC0-1.0 y modelo MIT. El bundle es una conversion de proveedor, no un archivo SQLite producido por Microsoft.

El bundle se descarga localmente a `data/raw/`, directorio ignorado por Git. `scripts/etl/adventureworks.py` primero verifica el manifiesto pinneado, el tamano y SHA-256 de cada parte, y despues el ZIP ensamblado. No descargar ni consultar `solucion-referencia/`.

El snapshot contiene tablas ajenas al prototipo, incluidas tablas de personas y hashes de password del conjunto de muestra. El ETL solo debe seleccionar las tablas de producto, categoria, inventario propio, proveedor y compras necesarias; no exportar tablas `Person`, datos de credenciales ni PII a `data/processed/`, fixtures, Git o logs. Los precios de compra son historicos y `StandardCost` no equivale a costo de adquisicion real.

Los comandos de descarga, verificacion, generacion de plantilla CSV (`12` pestañas en `data/processed/sheets/`) e inspeccion `--dry-run` son:

```bash
./.tools/uv run python scripts/etl/adventureworks.py download --output data/raw
./.tools/uv run python scripts/etl/adventureworks.py verify --manifest data/raw/manifest.json --archive data/raw/adventureworks.zip --parts-directory data/raw
./.tools/uv run python scripts/etl/format_sheets.py
./.tools/uv run python scripts/etl/import_sheets.py --dry-run --dataset all
```

Los datos sinteticos de ofertas no se mezclan con el snapshot original; toda oferta complementaria debe llevar `source=synthetic_demo`.
