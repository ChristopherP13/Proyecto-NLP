# PymePilot AI

Proyecto academico de PLN para una distribuidora colombiana de bicicletas, repuestos y accesorios. Propone un agente n8n con grounding y reglas deterministas, Telegram para clientes y Streamlit como CRM administrativo.

## Estado actual

Actualizado al 29 de noviembre de 2026. El repositorio incluye la especificación SDD, cuatro workflows exportados y validados para n8n `2.47.3`, contratos JSON Schema `v1` (`admin-read`, `admin-chat`, `admin-write`), el esquema técnico, idempotente, de caché TRM y autorregistro de clientes en PostgreSQL (`001_technical_state.sql`, `002_write_intents.sql`, `003_trm_cache.sql`, `004_customer_registration.sql`), el ETL de AdventureWorks (260 productos filtrados, 0 huérfanos, 12 pestañas marcadas como históricas), el optimizador determinista `Decimal` COP/USD con allowlist pública (`DOM-03`), la consulta GET y caché TTL TRM (`DOM-02`), el evaluador NLP offline de 50 casos (`NLP-01`), PDFs público e interno separados e inspeccionados visualmente (`DOC-01`), la suite de seguridad `tests/security/` (`9 passed`), la suite Node en contenedor `n8n` (`93 passed`), el flujo determinista de Telegram (`/start`, `/nuevo`, `/cotizaciones`, `/pedidos`, `/estado`, constructor de propuestas `Construir Propuesta Determinista` y botones separados `Confirmar cotización` -> `Confirmar pedido` en `SEC-03`/`TG-02`) y el poller privado saliente (`scripts/telegram/poller.py`, perfil Compose `telegram`, `14 passed`).

En la verificación en vivo con Docker Compose (`postgres` 17.7, `n8n` `2.47.3`, `streamlit` bajo `--profile app` y `telegram-poller` bajo `--profile telegram`), los servicios operan en red interna. Se comprobaron en vivo la comunicación `streamlit -> http://n8n:5678`, la lectura real de las 8 pestañas de Google Sheets vía `/webhook/v1/admin/read`, rechazo fail-closed HTTP `401`, el agente administrativo con OpenRouter `T=0`, memoria y aislamiento entre sesiones en `/webhook/v1/admin/chat` (`N8N-02`), las validaciones y preview/tampering en `/webhook/v1/admin/write` (`N8N-01`), 6 pruebas persistentes contra el contenedor PostgreSQL real (`SEC-01` + `DOM-02` + `reserve_customer_registration`) y la prueba controlada en vivo contra Telegram Bot API (`TG-01`/`TG-02`: `/start` escribiendo `Customers` + `Audit`, `/nuevo` con rotación de sesiones, `/cotizaciones`, `/pedidos`, grounding `Products` + TRM oficial `3498.46`, emisión real del botón inline `Confirmar cotización` y bloqueo de prompt injection). Evidencia en `evidencias/runtime-verification.md`, `evidencias/live-integration-2026-11-28.md`, `evidencias/sec01-postgres-concurrency.md`, `evidencias/dom02-trm-cache.md`, `evidencias/pdf-publico/`, `evidencias/pdf-interno/`, `evidencias/tg01-poller-check.md` y `evidencias/n8n-admin-write-check.md`.

El CRM Streamlit (`CRM-01` + `CRM-02`) incorpora inicio de sesión sin autocompletado, control de acceso multiusuario por roles (`admin`, `operator`, `viewer`) sobre almacén local `scrypt` (`0o600`), gestión de usuarios exclusiva para `admin` con verificación por contraseña, Dashboard (catálogo + periodo), Registros (tabla y ficha sin JSON crudo con paginación por flechas y descargas PDF separadas por rol en cotizaciones), Estadísticas (catálogo/ofertas y actividad diaria), Asistente administrativo con historial y JSON crudo saneado (`assistant.py`) y Operaciones confirmadas (`operations.py`) con selectores vivos (pedidos, proveedores, ofertas y productos), pestaña auditable `Eliminar / Dar de baja` (`cancelled`/`inactive`) y vista previa aislada de 2 pasos con verificación Admin. Quedan pendientes las capturas visuales de CRM posteriores al rediseño en `evidencias/crm-qa/`.

**PymePilot aún no está completo:** faltan la importación masiva controlada (`DAT-03`), las capturas visuales de CRM posteriores al rediseño (`CRM-01`), la presentación de hasta 10 diapositivas (`DOC-02`) y el cierre `QA-01`/`REL-01`. La infraestructura Compose + Dev Container (`INFRA-01`) y el flujo E2E completo de Telegram -> n8n -> PostgreSQL -> Google Sheets sandbox (`register_customer` -> `quote` -> `order`) ya fueron verificados en vivo (`evidencias/tg02-e2e-sheets.md`).

## Arquitectura prevista

- Google Sheets es la fuente de verdad comercial.
- PostgreSQL se reserva para estado tecnico, propuestas pendientes, deduplicacion e idempotencia.
- n8n mantiene agentes, grounding, validaciones, permisos, memoria y escrituras.
- Streamlit se comunica con n8n por DNS interno Compose (`http://n8n:5678`).
- Telegram es la interfaz de cliente. El plan evita publicar puertos; propone polling privado mientras no haya autorizacion para un webhook HTTPS publico.
- AdventureWorks es historico. Las ofertas de bicicleta que no existan en el dataset seran sinteticas y etiquetadas, no precios vigentes.

## Documentacion

- `SPEC.md`: problema, alcance e historias de usuario.
- `PLAN.md`: arquitectura, datos, seguridad y estrategia de pruebas.
- `TASKS.md`: tareas, dependencias y evidencia.
- `docs/MATRIZ_TRAZABILIDAD.md`: relacion entre requisitos y pruebas.
- `docs/CONTEXTO_ACADEMICO.md`: materiales de Clase 10 y 11 consultados.
- `docs/DICCIONARIO_DATOS.md`: procedencia y campos del modelo empresarial.
- `docs/LIMITACIONES.md`: estado de dependencias y pruebas externas.
- `evidencias/dependencies-and-secrets.md`: resolucion y gates de Python.
- `evidencias/tool-bootstrap.md`: instalacion local de uv y validadores SDD.
- `skills/`: seis procedimientos reutilizables de PymePilot.
- `evidencias/`: verificaciones locales, procedencia y consultas publicas.

## Entorno de desarrollo

El proyecto fija dependencias Python con uv local en `.tools/uv`; el entorno virtual y la cache quedan dentro del checkout e ignorados por Git:

```bash
bash scripts/setup/bootstrap_uv.sh
make sync
./.tools/uv run --script scripts/setup/bootstrap_local_env.py
make export
make test
make type
make lint
make format-check
make sdd-check
./.tools/uv run python scripts/verification/validate_workflows.py --version 2.47.3
./.tools/uv run python scripts/verification/inspect_pdfs.py --pdf evidencias/pdf-publico/cotizacion-publica-demo.pdf --render-dir evidencias/pdf-publico
make compose-config  # requiere Docker
```

La resolucion, sincronizacion de dependencias y export runtime a `app/requirements.txt` ya se comprobaron con Python 3.14.4. Antes de Compose, copia `.env.example` a `.env` y define el password local de PostgreSQL y la clave de cifrado n8n; `.env` esta ignorado por Git. Aplica las migraciones SQL en `n8n/postgres/` (`001_technical_state.sql`, `002_write_intents.sql`, `003_trm_cache.sql`, `004_customer_registration.sql`). No crear una hoja ni importar datos reales hasta tener autorizacion del propietario. El servicio Streamlit usa el profile `app` y el lanzador `streamlit_app.py`. Para ejecutarlo localmente desde la raiz: `./.tools/uv run streamlit run streamlit_app.py`. Para operar el poller privado saliente de Telegram tras reimportar los workflows en n8n: `./.tools/uv run python scripts/telegram/poller.py --check-only` y `docker compose --profile app --profile telegram up -d telegram-poller`.

## Licencia y datos

El codigo de este proyecto se ofrece bajo MIT. AdventureWorks conserva su atribucion/licencia y su naturaleza de datos historicos. Los datos complementarios sinteticos se identifican en su campo `source` y en las vistas.
