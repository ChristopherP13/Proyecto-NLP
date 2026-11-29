# PymePilot AI

Proyecto academico de PLN para una distribuidora colombiana de bicicletas, repuestos y accesorios. Propone un agente n8n con grounding y reglas deterministas, Telegram para clientes y Streamlit como CRM administrativo.

## Estado actual

Actualizado al 29 de noviembre de 2026. El repositorio incluye la especificación SDD, cuatro workflows exportados y validados para n8n `2.47.3`, contratos JSON Schema `v1` (`admin-read`, `admin-chat`, `admin-write`), el esquema técnico e idempotente en PostgreSQL (`001_technical_state.sql`, `002_write_intents.sql`), el ETL de AdventureWorks (260 productos filtrados, 0 huérfanos, 12 pestañas marcadas como históricas), el optimizador determinista `Decimal` COP/USD con allowlist pública (`DOM-03`), el evaluador NLP offline de 50 casos (`NLP-01`), la consulta GET real a Socrata TRM (`DOM-02` parcial; falta caché TTL en PostgreSQL y persistencia en `Quotes`), la suite de seguridad `tests/security/` (`9 passed`) y los productores de propuesta `quote` y botón/token `order` separados en Telegram (`SEC-03`/`TG-02`).

En la verificación en vivo con Docker Compose (`postgres` 17.7, `n8n` `2.47.3` y `streamlit` bajo `--profile app`), los tres servicios operan saludables en red interna y en `127.0.0.1:8501`/`5678`. Se comprobaron en vivo la comunicación `streamlit -> http://n8n:5678`, la lectura real de las 8 pestañas de Google Sheets vía `/webhook/v1/admin/read`, rechazo fail-closed HTTP `401`, el agente administrativo con OpenRouter `T=0`, memoria y aislamiento entre sesiones en `/webhook/v1/admin/chat` (`N8N-02`), las validaciones y preview/tampering en `/webhook/v1/admin/write` (`N8N-01`), y 4 pruebas persistentes contra el contenedor PostgreSQL real (`SEC-01`). Evidencia en `evidencias/runtime-verification.md`, `evidencias/live-integration-2026-11-28.md`, `evidencias/sec01-postgres-concurrency.md` y `evidencias/n8n-admin-write-check.md`.

El CRM Streamlit (`CRM-01` + `CRM-02`) incorpora inicio de sesión sin autocompletado, control de acceso multiusuario por roles (`admin`, `operator`, `viewer`) sobre almacén local `scrypt` (`0o600`), gestión de usuarios exclusiva para `admin` con verificación por contraseña, Dashboard (catálogo + periodo), Registros (tabla y ficha sin JSON crudo con paginación por flechas), Estadísticas (catálogo/ofertas y actividad diaria), Asistente administrativo con historial y JSON crudo saneado (`assistant.py`) y Operaciones confirmadas (`operations.py`) con selectores vivos (pedidos, proveedores, ofertas y productos), pestaña auditable `Eliminar / Dar de baja` (`cancelled`/`inactive`) y vista previa aislada de 2 pasos con verificación Admin (`121 passed` suite local + `4 passed` integración PostgreSQL). Quedan pendientes las capturas visuales posteriores al rediseño en `evidencias/crm-qa/`.

**PymePilot aún no está completo:** faltan la caché TTL de TRM y su persistencia en `Quotes` (`DOM-02`), el poller privado de Telegram (`TG-01`) y prueba end-to-end con Bot API real (`TG-02`), la escritura controlada en una hoja sandbox de Google Sheets (`DAT-03`/`N8N-03`, no ejecutada por política hasta autorización explícita), los PDFs públicos e internos inspeccionados (`DOC-01`), la presentación de hasta 10 diapositivas (`DOC-02`) y el cierre `QA-01`/`REL-01`.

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
make compose-config  # requiere Docker
```

La resolucion, sincronizacion de dependencias y export runtime a `app/requirements.txt` ya se comprobaron con Python 3.14.4. Antes de Compose, copia `.env.example` a `.env` y define el password local de PostgreSQL y la clave de cifrado n8n; `.env` esta ignorado por Git. No crear una hoja ni importar datos reales hasta tener autorizacion del propietario. El servicio Streamlit usa el profile `app` y el lanzador `streamlit_app.py`. Para ejecutarlo localmente desde la raiz: `./.tools/uv run streamlit run streamlit_app.py`.

## Licencia y datos

El codigo de este proyecto se ofrece bajo MIT. AdventureWorks conserva su atribucion/licencia y su naturaleza de datos historicos. Los datos complementarios sinteticos se identifican en su campo `source` y en las vistas.
