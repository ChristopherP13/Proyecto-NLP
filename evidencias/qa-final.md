# Acta QA-01: Verificación final por capas

- **Fecha de verificación:** 2026-12-01 (`2026-12-02T02:04Z`)
- **Rama base:** `feat/n8n-workflows`
- **Alcance:** Verificación integral previa a cierre (`make ci`, workflows n8n `2.47.3`, runtime Node en contenedor oficial, PostgreSQL vivo `test_technical_state.py`, conectividad host loopback y red interna Compose, `DAT-03 --dry-run`, inspección PDF + renders PNG de `DOC-01`/`DOC-02`, escaneo de secretos/PII y consolidación de evidencia E2E en vivo).

---

## 1. Resumen por capa de verificación

| Capa | Comando / Fuente | Resultado real observado | Estado |
|---|---|---|---|
| Lint Python | `./.tools/uv run ruff check .` (`make ci`) | `All checks passed!` | PASS |
| Formato Python | `./.tools/uv run ruff format --check .` (`make ci`) | `127 files already formatted` | PASS |
| Tipado estricto | `./.tools/uv run basedpyright` (`make ci`) | `0 errors, 0 warnings, 0 notes` | PASS |
| Suite Python (`pytest`) | `./.tools/uv run pytest` (`make ci`) | `183 passed, 6 skipped in 16.47s` (los 6 omitidos son `tests/integration/test_technical_state.py` sin PG en sandbox) | PASS (unit/UI/security) |
| Validadores SDD | `validate_sdd.py` + `validate_traceability.py` (`make ci`) | Ambos exit `0` (`SDD validation passed`, `Traceability validation passed`) | PASS |
| Workflows n8n `2.47.3` | `./.tools/uv run python scripts/verification/validate_workflows.py --version 2.47.3` | `Workflow validation passed (4 workflows) for n8n 2.47.3` | PASS |
| Suite Node en `n8nio/n8n:2.47.3` (3 archivos core) | `docker run --rm --entrypoint node ... --test workflow_commercial workflow_auth workflow_writer` | `tests 87, pass 87, fail 0` (`222.86 ms`) en corte inicial; ampliada a `96 passed` en suite completa | PASS |
| Suite Node en `n8nio/n8n:2.47.3` (4 archivos `.mjs`) | `docker run --rm --entrypoint node ... --test` incluyendo `workflow_crm_read.test.mjs` | `96` tests (`pass 96, fail 0, skipped 0`, `327.99ms`) | PASS |
| `DAT-03` (`--dry-run --dataset all`) | `./.tools/uv run python scripts/etl/import_sheets.py --dry-run --dataset all` | `total_selected_rows = 559`, `external_requests_sent = 0`, `confirm_token = APPLY:all:ac23cb4f7e41` | PASS (offline) |
| `DOC-01` PDF público | `inspect_pdfs.py` sobre `evidencias/pdf-publico/cotizacion-publica-demo.pdf` | `passed: true`, `page_count: 1`, `extracted_text_length: 1072`, `findings: []` | PASS |
| `DOC-01` PDF interno | `inspect_pdfs.py` sobre `evidencias/pdf-interno/informe-interno-demo.pdf` | `passed: true`, `page_count: 2`, `extracted_text_length: 2276`, `findings: []` | PASS |
| `DOC-02` Presentación PDF | `inspect_pdfs.py` sobre `Presentacion.pdf` (`--max-pages 10`) + revisión visual `page-01..10.png` | `passed: true`, `page_count: 10`, `extracted_text_length: 16971`, `findings: []`; 10 PNGs legibles | PASS |
| `NLP-01` offline (50 casos) | `evidencias/nlp-metrics.json` (`evaluate_nlp.py`) | `intent_accuracy = 0.98`, `intent_macro_f1 = 0.9766`, `entity_micro_f1 = 1.0`, `security_block_accuracy = 1.0` | PASS (offline) |
| Compose (`app` + `telegram`) y conectividad | `docker compose ... --profile app --profile telegram ps`, `curl` loopback y probes internos | 5 servicios activos (`Up 52 minutes`, `postgres` y `n8n` `healthy`); host `streamlit_host:200`, `n8n_host:200`; red interna `pg_isready`, `streamlit->n8n: 200`, `poller->n8n: 200`, `workspace->n8n: 200`, `workspace->streamlit: 200` | PASS |
| PostgreSQL viva (`SEC-01` / `DOM-02`) | `PYME_REQUIRE_PG_INTEGRATION=1 ./.tools/uv run pytest tests/integration/test_technical_state.py -q` | `6 passed in 6.67s` (ejecución viva contra contenedor PostgreSQL; complementa `evidencias/sec01-postgres-concurrency.md` y `evidencias/dom02-trm-cache.md`) | PASS |
| Escaneo de secretos y PII | Python sobre `210` rastreados + `22` nuevos sin ignorar (`181` textos) + revisión PII en `tg02-e2e-sheets.md` | `0` secretos (`sk-or-`, tokens Telegram, `PRIVATE KEY`, `GOCSPX-`); `.env` y `.pymepilot_users.json` no rastreados (`False`); `0` PII | PASS |

---

## 2. Detalle de verificaciones ejecutadas en esta sesión

### 2.1. Entregas revisadas (`dat03`, `telegram-docs`, `presentation`)
- **`DAT-03` (`scripts/seed/`, `scripts/etl/import_sheets.py`, `tests/unit/test_import_sheets.py`, `evidencias/sheets-import.md`):**
  - `ruff check`, `ruff format --check` (`4 files already formatted`), `basedpyright` (`0 errors, 0 warnings, 0 notes`) y `pytest tests/unit/test_import_sheets.py -q` (`11 passed in 0.25s`).
  - Sin uso de `Any`, `cast`, `type: ignore`, `pandas` ni `except Exception`.
  - Confirmado que no se ejecutó `--apply` contra Google Sheets externo (`external_requests_sent = 0` en `historical` `552` filas, `synthetic` `7` filas, `all` `559` filas).
  - `plan_sha256` y `confirm_token` verificados:
    - `historical`: `33555240ad390dcc0bdc839f5ac4720a1fb3ea699844291eb322c0b0687143e7` (`APPLY:historical:33555240ad39`)
    - `synthetic`: `293081e3a94d7a3baff4ced5a32cca548c7d3a6b908a9de102f2886d22c3d94b` (`APPLY:synthetic:293081e3a94d`)
    - `all`: `ac23cb4f7e415e8bfcffde383d6df04f19d41b929ad157c3370e4a41f4027454` (`APPLY:all:ac23cb4f7e41`)
- **`telegram-docs` (`evidencias/tg02-e2e-sheets.md`):**
  - Secciones 1 y 2 intactas; sección 3 contrastada contra `/home/johan/Descargas/ChatExport_2026-12-01/result.json`.
  - Concuerda exactamente con los hechos de `2026-11-29` y `2026-12-01`: bloqueos de `supplier_id`, margen, costo interno e IDs de proveedores; rotación `/nuevo`; rechazos de texto libre (`Continuemos`, `Cotizar`, `Manda el botón de confirmación`); transición CRM -> `/estado` (`ORD-OP-a55d02a9-b231-4bea-b53f-f94ebf2d34ee` `Confirmado` -> `Esperando abastecimiento` a las `2026-12-01 21:16:24 UTC`); rechazos deterministas de `AW-822` y conversión USD sin TRM; ciclos adicionales (`AW-750` x5 `793.750 COP` y `AW-749` x10 con TRM `3495.77 COP/USD` -> `19.270.490 COP`) y comandos `/cotizaciones`, `/pedidos`, `/estado`.
  - Escaneo PII/secretos: `0` nombres personales, usernames, IDs numéricos de usuario/chat de Telegram, teléfonos ni tokens.
- **`presentation` (`presentacion/build_presentation.py`, `presentacion/slides.json`, `tests/unit/test_presentation.py`, `Presentacion.pdf`, `evidencias/presentacion/`):**
  - `evidencias/presentacion/inspection.json` reporta `passed: true`, `page_count: 10`, `extracted_text_length: 16971`, `missing_required: []`, `forbidden_hits: []`, `findings: []`.
  - `tests/unit/test_presentation.py`: `4 passed in 3.85s` (CP1252 limpio, dimensiones `841.89 x 473.39 pts`, ausencia de `SUP-DEMO-01` y secretos).
  - Inspección visual directa de `evidencias/presentacion/page-01.png` .. `page-10.png` mediante `read_file`: todas las 10 diapositivas muestran texto legible, sin solapamientos ni recortes.

### 2.2. Topología Docker Compose y conectividad observada
Salida real de `docker compose -f docker-compose.yml -f /home/johan/.config/pymepilot/docker-compose.local.yml --profile app --profile telegram ps`:
- `proyecto-nlp-n8n-1` (`n8n`, `n8nio/n8n:2.47.3`): `Up 52 minutes (healthy)`, `127.0.0.1:5678->5678/tcp`
- `proyecto-nlp-postgres-1` (`postgres`, `postgres:17.7-alpine`): `Up 52 minutes (healthy)`, `5432/tcp` (solo red interna, sin puerto en host)
- `proyecto-nlp-streamlit-1` (`streamlit`, `proyecto-nlp-streamlit`): `Up 52 minutes`, `127.0.0.1:8501->8501/tcp`
- `proyecto-nlp-telegram-poller-1` (`telegram-poller`, `proyecto-nlp-telegram-poller`): `Up 52 minutes`, `8501/tcp`
- `proyecto-nlp-workspace-1` (`workspace`, `proyecto-nlp-workspace`): `Up 52 minutes`, `8501/tcp`

Health checks en loopback del host:
- `curl -fsS -o /dev/null -w "streamlit_host:%{http_code}\n" http://127.0.0.1:8501/_stcore/health` -> `streamlit_host:200`
- `curl -fsS -o /dev/null -w "n8n_host:%{http_code}\n" http://127.0.0.1:5678/healthz` -> `n8n_host:200`

Conectividad interna entre contenedores (sin exponer secretos):
- `docker compose exec -T postgres pg_isready -U pymepilot -d pymepilot` -> `/var/run/postgresql:5432 - accepting connections`
- `streamlit -> http://n8n:5678/healthz` -> `streamlit->n8n: 200`
- `telegram-poller -> http://n8n:5678/healthz` -> `poller->n8n: 200`
- `workspace -> http://n8n:5678/healthz` y `http://streamlit:8501/_stcore/health` -> `workspace->n8n: 200 workspace->streamlit: 200`

Integración PostgreSQL en vivo:
- `PYME_REQUIRE_PG_INTEGRATION=1 ./.tools/uv run pytest tests/integration/test_technical_state.py -q` -> `6 passed in 6.67s`

### 2.3. Escaneo de secretos y archivos sensibles
- Archivos rastreados inspeccionados (`git ls-files`): `210`.
- Archivos nuevos no ignorados incluidos en el escaneo: `22`.
- Archivos de texto legibles escaneados: `181` (`0` coincidencias para `sk-or-`, tokens Telegram `\d{8,}:[A-Za-z0-9_-]{30,}`, bloques `PRIVATE KEY` y `GOCSPX-`).
- Confirmado en índice Git: `.env` rastreado = `False`; `.pymepilot_users.json` rastreado = `False`.

---

## 3. Evidencia previa en vivo incorporada al acta (no re-ejecutada contra APIs externas en este QA)

1. **`evidencias/live-integration-2026-11-28.md` (`INT-01`, `INT-02`, `N8N-01`, `N8N-02`):**
   - Lectura CRM real desde `proyecto-nlp-streamlit-1` a `http://n8n:5678/webhook/v1/admin/read` sobre `8` recursos (`products=260`, `suppliers=106`, `offers=4`, `inventory=188`, `policies=1`, etc.), rechazo HTTP `401` con token inválido, y chat administrativo con OpenRouter `T=0` (`/admin/chat`) con grounding e independencia de sesión.
2. **`evidencias/n8n-admin-write-check.md` (`N8N-01`):**
   - Verificación en vivo sobre `/webhook/v1/admin/write`: `401 UNAUTHORIZED`, `422 INVALID_STATE_TRANSITION`, `422 CONFIRMATION_REQUIRED`, `200 proposal_ready` (preview en PG) y `409 PREVIEW_MISMATCH` sin escribir en Google Sheets.
3. **`evidencias/tg01-poller-check.md` y `evidencias/tg02-e2e-sheets.md` (`TG-01`, `TG-02`, `N8N-03`):**
   - `14 passed` unitarios en `test_telegram_poller.py` + `3` ciclos E2E completos en vivo (`Telegram -> n8n -> PostgreSQL -> Google Sheets sandbox`) con `register_customer`, `quote`, `order`, `upsert_supplier` (vía CRM), `/cotizaciones`, `/pedidos` y `/estado`.

---

## 4. Pendientes, manuales y bloqueos externos vigentes

Los siguientes puntos permanecen abiertos y no se reportan como completados (`AGENTS.md` y `docs/LIMITACIONES.md`):

1. **`CRM-01` — Capturas de navegador post-rediseño:** no ejecutadas en esta máquina porque no hay navegador ni driver instalado (`which chromium`, `chromium-browser`, `google-chrome`, `playwright` sin resultados). Las pruebas automatizadas `AppTest` de Streamlit sí pasan en `make ci`.
2. **`DAT-03 --apply` externo a Google Sheets:** pendiente de autorización explícita de escritura masiva, `--spreadsheet-id`, `GOOGLE_SHEETS_ACCESS_TOKEN` y `--confirm-token`. Solo se validó `--dry-run` (`external_requests_sent = 0`) y pruebas unitarias con writer en memoria.
3. **Prueba en vivo con segunda cuenta real de Telegram (`TG-02` multi-actor):** el aislamiento entre sesiones se verificó en vivo mediante `/nuevo` (`evidencias/tg02-e2e-sheets.md`) y el bloqueo multi-actor en pruebas unitarias/Node (`tests/security/test_confirmations.py`, `workflow_writer.test.mjs`), pero falta la prueba manual en vivo con una segunda cuenta real de Telegram.
4. **Propagación de actor/rol RBAC firmado hacia `n8n`:** la separación `admin`/`operator`/`viewer` opera hoy en la capa de sesión, proyección y vistas de Streamlit (`app/services/users.py`); los webhooks `n8n` autentican únicamente el token compartido `X-Pyme-Token` (documentado como mejora post-MVP en `docs/LIMITACIONES.md#mejoras-futuras-roadmap-post-mvp`).
5. **Grabación / ejecución cronometrada de la demo (`<= 10 min`):** guion alineado con `docs/DEMO.md` y Diapositiva 9 de `Presentacion.pdf`, pendiente de ejecución cronometrada final por el equipo.
