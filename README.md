# PymePilot AI

Proyecto academico de PLN para una distribuidora colombiana de bicicletas, repuestos y accesorios. Propone un agente n8n con grounding y reglas deterministas, Telegram para clientes y Streamlit como CRM administrativo.

## Estado actual

Actualizado al 1 de diciembre de 2026. El repositorio incluye la especificación SDD completa, cuatro workflows exportados y validados para n8n `2.47.3`, contratos JSON Schema `v1` (`admin-read`, `admin-chat`, `admin-write`), el esquema técnico en PostgreSQL (`001_technical_state.sql`, `002_write_intents.sql`, `003_trm_cache.sql`, `004_customer_registration.sql`), el ETL de AdventureWorks (`260` productos filtrados, `0` huérfanos, `12` pestañas de plantilla para Sheets), la exportación aislada `synthetic_demo` y el importador controlado `--dry-run` (`DAT-03`, `historical` `552` / `synthetic` `7` / `all` `559` con `0` requests externos), el optimizador determinista `Decimal` COP/USD con allowlist pública (`DOM-03`), la consulta GET y caché TTL TRM (`DOM-02`), el evaluador NLP offline de 50 casos (`NLP-01`), los PDFs público e interno separados (`DOC-01`), la presentación ejecutiva en 10 diapositivas 16:9 (`DOC-02`, `Presentacion.pdf` e inspección visual `evidencias/presentacion/`), la suite de seguridad `tests/security/`, la suite Node en contenedor `n8n:2.47.3`, la suite Python en `make ci` más la suite de integración PostgreSQL en vivo (`PYME_REQUIRE_PG_INTEGRATION=1`), el flujo determinista de Telegram (`/start`, `/nuevo`, `/cotizaciones`, `/pedidos`, `/estado`, `/pdf [CODIGO]`, `Construir Propuesta Determinista`, botones separados `Confirmar cotización` -> `Confirmar pedido` en `SEC-03`/`TG-02` y entrega de cotización pública en PDF por `sendDocument` bajo doble allowlist) y el poller privado saliente (`scripts/telegram/poller.py`, perfil Compose `telegram`).

En la verificación en vivo con Docker Compose (`proyecto-nlp-postgres-1` 17.7 `healthy`, `proyecto-nlp-n8n-1` `2.47.3` `healthy`, `proyecto-nlp-streamlit-1` bajo `--profile app`, `proyecto-nlp-telegram-poller-1` bajo `--profile telegram` y `proyecto-nlp-workspace-1`, todos `Up 52 minutes`), los servicios operan en red interna y loopback privado (`127.0.0.1:8501` y `127.0.0.1:5678`). Se comprobaron en vivo los health checks del host (`http://127.0.0.1:8501/_stcore/health` -> `200`, `http://127.0.0.1:5678/healthz` -> `200`), la conectividad interna (`postgres` `pg_isready` -> `/var/run/postgresql:5432 - accepting connections`, `streamlit->n8n: 200`, `poller->n8n: 200`, `workspace->n8n: 200`, `workspace->streamlit: 200`), la re-ejecución viva de PostgreSQL (`tests/integration/test_technical_state.py`: `6 passed in 6.67s`), la lectura real de 8 pestañas de Google Sheets vía `/webhook/v1/admin/read`, rechazo fail-closed HTTP `401`, el agente administrativo con OpenRouter `T=0`, memoria y aislamiento entre sesiones en `/webhook/v1/admin/chat` (`N8N-02`), las validaciones y preview/tampering en `/webhook/v1/admin/write` (`N8N-01`) y el flujo E2E en vivo Telegram -> n8n -> PostgreSQL -> Google Sheets sandbox (`TG-01`/`TG-02`: `/start`, `/nuevo`, 3 ciclos completos `quote` -> `order` sobre `AW-749` y `AW-750` con TRMs `3498.46` y `3495.77 COP/USD`, transición administrativa en CRM reflejada en vivo por `/estado` sobre `ORD-OP-a55d02a9...`, rechazos deterministas `AW-822`/texto libre/USD sin TRM, bloqueo de prompt injection, `/cotizaciones` y `/pedidos`). Evidencia en `evidencias/qa-final.md`, `evidencias/release-check.md`, `evidencias/sheets-import.md`, `evidencias/presentacion/`, `evidencias/tg02-e2e-sheets.md`, `evidencias/runtime-verification.md`, `evidencias/live-integration-2026-11-28.md`, `evidencias/n8n-admin-write-check.md` y `evidencias/admin-password-reset-offline-2026-12-02.md`.

El CRM Streamlit (`CRM-01` + `CRM-02`) incorpora inicio de sesión sin autocompletado, control de acceso multiusuario por roles (`admin`, `operator`, `viewer`) sobre almacén local `scrypt` (`0o600`), gestión de usuarios exclusiva para `admin` (incluyendo CLI local offline `scripts/setup/manage_users.py reset-admin`), Dashboard (catálogo + periodo), Registros (tabla y ficha sin JSON crudo con paginación por flechas y descargas PDF separadas por rol en cotizaciones), Estadísticas (catálogo/ofertas y actividad diaria), Asistente administrativo con historial y JSON crudo saneado (`assistant.py`) y Operaciones confirmadas (`operations.py`) con selectores vivos (pedidos, proveedores, ofertas y productos), pestaña auditable `Eliminar / Dar de baja` (`cancelled`/`inactive`) y vista previa aislada de 2 pasos con verificación Admin.

## Qué falta por hacer

PymePilot AI es un prototipo académico (`adventureworks_*` + `synthetic_demo`) y documenta con transparencia sus pendientes manuales, externos y post-MVP (`docs/LIMITACIONES.md` y `evidencias/qa-final.md`):

### Pendientes manuales y externos para el cierre final y demo

1. **Capturas de navegador `CRM-01` post-rediseño:** pendientes porque el host actual no tiene Chromium, Google Chrome ni Playwright instalados (las pruebas automatizadas `AppTest` de Streamlit sí pasan en `make ci`, y existen capturas previas al rediseño en `evidencias/crm-qa/`).
2. **Prueba en vivo con segunda cuenta real de Telegram (`TG-02` / `AC-13`):** el aislamiento multi-actor ya está cubierto por pruebas unitarias/Node (`93 passed`, `tests/security/`) y por rotación `/nuevo` en vivo, faltando la verificación manual en vivo con una segunda cuenta real de Telegram.
3. **Ensayo cronometrado de la demo (`<= 10 min`, `AC-37` -> `evidencias/demo-run.md`):** el guion está listo en `docs/DEMO.md` y `Presentacion.pdf` (Diapositiva 9), pendiente de ejecución cronometrada final y registro en `evidencias/demo-run.md`.
4. **Publicación remota (`git push` / integración):** el trabajo verificado se encuentra en commits locales sobre `feat/n8n-workflows`; la publicación remota e integración final se harán cuando el equipo lo decida.

### Opcional sujeto a autorización externa

- **Importación masiva con `DAT-03 --apply` (`scripts/etl/import_sheets.py --apply`):** solo necesaria para poblar una hoja de Google Sheets nueva desde cero con autorización explícita (`--spreadsheet-id`, `GOOGLE_SHEETS_ACCESS_TOKEN` y `--confirm-token`). La hoja de pruebas `PymePilot_Sandbox` ya está poblada y verificada en vivo (`evidencias/tg02-e2e-sheets.md`, `evidencias/live-integration-2026-11-28.md`).

### Mejoras futuras (roadmap post-MVP)

Las evoluciones fuera del alcance del MVP académico —propagación de identidad/RBAC firmada hacia `n8n` y `sheets-writer`, webhook HTTPS aislado para Telegram, evaluación comparativa del LLM en vivo, provisión automatizada con `DAT-03 --apply` y extensión productiva con pyme real— están documentadas por separado en [`docs/LIMITACIONES.md#mejoras-futuras-roadmap-post-mvp`](docs/LIMITACIONES.md#mejoras-futuras-roadmap-post-mvp).

## Arquitectura implementada

- Google Sheets es la fuente de verdad comercial.
- PostgreSQL se reserva para estado técnico, propuestas pendientes, caché TTL de TRM, deduplicación e idempotencia.
- n8n mantiene agentes, grounding, validaciones, permisos de servicio, memoria y escrituras serializadas.
- Streamlit es el CRM administrativo delgado y se comunica con n8n por DNS interno Compose (`http://n8n:5678`).
- Telegram es la interfaz de cliente y opera mediante polling privado saliente (`scripts/telegram/poller.py`, perfil `telegram`) sin publicar puertos; un webhook HTTPS queda como alternativa post-MVP cuando exista autorización.
- AdventureWorks aporta un catálogo histórico (`adventureworks_original` / `adventureworks_derived`); las ofertas de demostración son sintéticas y están etiquetadas como `synthetic_demo`, nunca presentadas como precios vigentes.

## Documentacion

- `SPEC.md`: problema, alcance e historias de usuario.
- `PLAN.md`: arquitectura, datos, seguridad y estrategia de pruebas.
- `TASKS.md`: tareas, dependencias y evidencia.
- `docs/MATRIZ_TRAZABILIDAD.md`: relacion entre requisitos y pruebas.
- `docs/CONTEXTO_ACADEMICO.md`: materiales de Clase 10 y 11 consultados.
- `docs/DICCIONARIO_DATOS.md`: procedencia y campos del modelo empresarial.
- `docs/LIMITACIONES.md`: estado de dependencias, bloqueos, evidencia verificada y sección `Mejoras futuras (roadmap post-MVP)`.
- `docs/DEMO.md`: guion de demostracion de maximo 10 minutos.
- `Presentacion.pdf` y `presentacion/`: presentacion ejecutiva en 10 diapositivas y fuente JSON/Python.
- `evidencias/qa-final.md` y `evidencias/release-check.md`: acta de verificacion integral y cierre local.
- `skills/`: seis procedimientos reutilizables de PymePilot.
- `evidencias/`: verificaciones locales, procedencia y consultas publicas.

## Entorno de desarrollo y comandos reproducibles

El proyecto fija dependencias Python con uv local en `.tools/uv`; el entorno virtual y la cache quedan dentro del checkout e ignorados por Git:

```bash
bash scripts/setup/bootstrap_uv.sh
make sync
./.tools/uv run --script scripts/setup/bootstrap_local_env.py
make export
make ci
./.tools/uv run python scripts/verification/validate_workflows.py --version 2.47.3
./.tools/uv run python scripts/seed/export_synthetic_demo.py --input-dir data/processed/sheets --output-dir output/synthetic_demo
./.tools/uv run python scripts/etl/import_sheets.py --dry-run --dataset all
./.tools/uv run python presentacion/build_presentation.py --output Presentacion.pdf
./.tools/uv run python scripts/verification/inspect_pdfs.py --pdf evidencias/pdf-publico/cotizacion-publica-demo.pdf --render-dir evidencias/pdf-publico
./.tools/uv run python scripts/verification/inspect_pdfs.py --pdf Presentacion.pdf --render-dir evidencias/presentacion --max-pages 10 --require-text PymePilot --require-text AdventureWorks --require-text synthetic_demo --require-text TRM --forbid-text SUP-DEMO-01 --report evidencias/presentacion/inspection.json
make compose-config  # requiere Docker
docker run --rm --entrypoint node -v "$PWD":/work -w /work n8nio/n8n:2.47.3 --test tests/unit/workflow_commercial.test.mjs tests/unit/workflow_auth.test.mjs tests/unit/workflow_writer.test.mjs tests/unit/workflow_crm_read.test.mjs
```

La resolucion, sincronizacion de dependencias y export runtime a `app/requirements.txt` ya se comprobaron con Python 3.14 (`.python-version`). Antes de Compose, copia `.env.example` a `.env` (o usa `scripts/setup/bootstrap_local_env.py`) y define el password local de PostgreSQL y la clave de cifrado n8n; `.env` esta ignorado por Git. Aplica las migraciones SQL en `n8n/postgres/` (`001_technical_state.sql`, `002_write_intents.sql`, `003_trm_cache.sql`, `004_customer_registration.sql`). No crear una hoja ni importar datos reales hasta tener autorizacion del propietario. El servicio Streamlit usa el profile `app` y el lanzador `streamlit_app.py`; para ejecutarlo localmente desde la raiz: `./.tools/uv run streamlit run streamlit_app.py` (y `PYTHONPATH=. ./.tools/uv run python scripts/setup/manage_users.py list` para gestionar usuarios internos). Para operar el poller privado saliente de Telegram tras reimportar los workflows en n8n: `./.tools/uv run python scripts/telegram/poller.py --check-only` y `docker compose --profile app --profile telegram up -d`. Si actualizas la entrega PDF de cotizaciones, recuerda **reimportar `n8n/workflows/telegram-customer.json` en n8n** y **reiniciar `telegram-poller`** (`docker compose --profile telegram restart telegram-poller`) antes de probar `/pdf` o la confirmación `quote` en vivo.

## Licencia y datos

El codigo de este proyecto se ofrece bajo MIT. AdventureWorks conserva su atribucion/licencia y su naturaleza de datos historicos. Los datos complementarios sinteticos se identifican en su campo `source` y en las vistas.
