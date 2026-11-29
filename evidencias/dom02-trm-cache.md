# Evidencia DOM-02: Caché TRM con TTL en PostgreSQL y persistencia en Quotes

Fecha: 2026-11-29  
Componentes verificados:
- [003_trm_cache.sql](file:///home/johan/Proyecto-NLP/n8n/postgres/003_trm_cache.sql)
- [trm_cache.py](file:///home/johan/Proyecto-NLP/app/services/trm_cache.py)
- [test_trm.py](file:///home/johan/Proyecto-NLP/tests/unit/test_trm.py)
- [test_technical_state.py](file:///home/johan/Proyecto-NLP/tests/integration/test_technical_state.py)
- [workflow_writer.test.mjs](file:///home/johan/Proyecto-NLP/tests/unit/workflow_writer.test.mjs)

## 1. Migración PostgreSQL (`003_trm_cache.sql`)

Aplicada sobre PostgreSQL `17.7-alpine` en Compose (`docker compose exec -T postgres psql`):
- Tabla `trm_cache` (`PRIMARY KEY (business_date, currency_pair)`) con restricción de intervalo oficial (`valid_from <= business_date <= valid_to`), valor positivo, unidad `COP` y expiración estrictamente posterior a `retrieved_at`.
- `upsert_trm_cache(...)`: limita automáticamente `expires_at` al mínimo entre `retrieved_at + TTL` y el cierre del día `valid_to` en `America/Bogota`, rechazando tasas fuera de vigencia.
- `get_valid_trm_cache(...)`: devuelve la instantánea cacheada únicamente cuando el periodo oficial cubre `business_date` y `expires_at > clock_timestamp()`.

## 2. Servicio tipado Python (`TrmService`) y pruebas

- `pytest tests/unit/test_trm.py` -> **10 passed** (consulta oficial `32sa-8pi3.json`, límites inclusivos, caché por TTL en 1 sola llamada HTTP, recarga al vencer TTL, tope de expiración al fin de `valid_to` en `America/Bogota`, rechazo fail-closed cuando expira y la API falla, conversión a `TrmSnapshot`).
- `PYME_REQUIRE_PG_INTEGRATION=1 ./.tools/uv run pytest tests/integration/test_technical_state.py` -> **5 passed in 5.15s** (incluyendo `test_trm_cache_ttl_and_validity_bounds_in_postgres`: `upsert_trm_cache`, hit en `get_valid_trm_cache`, devolución nula al expirar TTL y rechazo SQL para fechas fuera de vigencia).

## 3. Persistencia TRM en `Quotes` (runtime `n8n` Node)

- `node --test tests/unit/workflow_writer.test.mjs` dentro de `n8nio/n8n:2.47.3` -> **87 passed, 0 failed** across all suites, incluyendo `USD quote persists full TRM evidence into Quotes and rejects missing or expired TRM`.
- Comprobado que toda cotización en USD persiste en el manifiesto de `Quotes`: `trm_pair`, `trm_value`, `trm_valid_from`, `trm_valid_to`, `trm_retrieved_at`, `trm_source` y `business_date`, y devuelve `failed` si falta TRM o está vencida. La escritura real sobre Google Sheets sandbox sigue gobernada por `N8N-03`.
