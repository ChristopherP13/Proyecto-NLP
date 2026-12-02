# Verificación de cierre local REL-01

- **Fecha:** 2026-12-01 (`2026-12-02T02:04Z`)
- **Rama actual:** `feat/n8n-workflows`
- **Alcance:** Sincronización documental (`README.md`, `docs/LIMITACIONES.md` con sección `Mejoras futuras (roadmap post-MVP)`, `TASKS.md`, `evidencias/qa-final.md`, `evidencias/release-check.md`), verificación de gates locales (`make ci`), validación de workflows (`n8n 2.47.3`), pruebas Node en contenedor `n8n`, prueba viva PostgreSQL (`test_technical_state.py`), conectividad Compose host/interna, revisión de escaneo de secretos (`evidencias/qa-final.md`) y estado Git local sin `git push`.

---

## 1. Salidas reales de `make ci`, `validate_workflows.py`, Node en `n8n`, PostgreSQL vivo y conectividad

Resultados verificados sobre la revisión vigente:

- **Comando `make ci` (sandbox, exit `0`):**
  - `./.tools/uv run ruff check .` -> `All checks passed!`
  - `./.tools/uv run ruff format --check .` -> `127 files already formatted`
  - `./.tools/uv run basedpyright` -> `0 errors, 0 warnings, 0 notes`
  - `./.tools/uv run pytest` -> `161 passed, 6 skipped in 13.47s` (los 6 omitidos corresponden a `tests/integration/test_technical_state.py` porque el contenedor PostgreSQL no es alcanzable desde el sandbox)
  - `./.tools/uv run --script scripts/verification/validate_sdd.py` -> `SDD validation passed for /home/johan/Proyecto-NLP`
  - `./.tools/uv run --script scripts/verification/validate_traceability.py` -> `Traceability validation passed for /home/johan/Proyecto-NLP`
- **Validación workflows (`n8n 2.47.3`):**
  - `./.tools/uv run python scripts/verification/validate_workflows.py --version 2.47.3` -> `Workflow validation passed (4 workflows) for n8n 2.47.3`
- **Suite Node en `n8nio/n8n:2.47.3` (4 archivos `.mjs`):**
  - `docker run --rm --entrypoint node -v /home/johan/Proyecto-NLP:/work -w /work n8nio/n8n:2.47.3 --test tests/unit/workflow_commercial.test.mjs tests/unit/workflow_auth.test.mjs tests/unit/workflow_writer.test.mjs tests/unit/workflow_crm_read.test.mjs` -> `93` tests (`pass 93, fail 0, skipped 0`, `227.78ms`)
- **Integración PostgreSQL en vivo (`SEC-01` / `DOM-02`):**
  - `PYME_REQUIRE_PG_INTEGRATION=1 ./.tools/uv run pytest tests/integration/test_technical_state.py -q` -> `6 passed in 6.67s`
- **Servicios Compose y conectividad verificada (5 servicios `Up 52 minutes`):**
  - `docker compose -f docker-compose.yml -f /home/johan/.config/pymepilot/docker-compose.local.yml --profile app --profile telegram ps`: `proyecto-nlp-n8n-1` (`Up 52 minutes (healthy)`, `127.0.0.1:5678->5678/tcp`), `proyecto-nlp-postgres-1` (`Up 52 minutes (healthy)`, `5432/tcp`), `proyecto-nlp-streamlit-1` (`Up 52 minutes`, `127.0.0.1:8501->8501/tcp`), `proyecto-nlp-telegram-poller-1` (`Up 52 minutes`), `proyecto-nlp-workspace-1` (`Up 52 minutes`).
  - Loopback host: `http://127.0.0.1:8501/_stcore/health` -> `streamlit_host:200`; `http://127.0.0.1:5678/healthz` -> `n8n_host:200`.
  - Red interna: `postgres` `pg_isready` -> `/var/run/postgresql:5432 - accepting connections`; `streamlit->n8n: 200`; `poller->n8n: 200`; `workspace->n8n: 200`, `workspace->streamlit: 200`.

---

## 2. Resumen del escaneo de secretos y archivos sensibles (`evidencias/qa-final.md`)

De acuerdo con la inspección registrada en `evidencias/qa-final.md` (cierre `QA-01`):

- **Cobertura:** `210` archivos rastreados (`git ls-files`) + `22` archivos nuevos sin ignorar (`181` archivos de texto legibles escaneados).
- **Patrones evaluados:** `sk-or-`, tokens Telegram (`\d{8,}:[A-Za-z0-9_-]{30,}`), bloques `PRIVATE KEY` y `GOCSPX-`.
- **Resultado:** `0` hallazgos de secretos. En `evidencias/tg02-e2e-sheets.md` se verificaron `0` PII (nombres personales, usernames, IDs numéricos de usuario/chat de Telegram o teléfonos).
- **Archivos locales fuera de Git:** `.env` rastreado = `False`; `.pymepilot_users.json` rastreado = `False`.

---

## 3. Estado Git local

Tras el cierre previo en `feat/n8n-workflows` (`769d460`, `b60928f`, `2cc11e6`, `a7e8bd4`), esta actualización documental consolida exclusivamente los 5 archivos permitidos para el commit local de cierre:

- `docs/LIMITACIONES.md`
- `README.md`
- `TASKS.md`
- `evidencias/qa-final.md`
- `evidencias/release-check.md`

### `git log --oneline -n 6` (previo al commit de esta actualización)

```text
a7e8bd4 (HEAD -> feat/n8n-workflows) docs(release): sync QA, traceability, limitations, and release check (QA-01, REL-01)
2cc11e6 docs(presentation): add 10-slide Presentacion.pdf source, renders, and tests (DOC-02)
b60928f docs(e2e): record sanitized live Telegram /estado and CRM round-trip evidence
769d460 feat(etl): add controlled Sheets import dry-run and synthetic separation (DAT-03)
b30c430 style(auth): format manage_users.py for ruff python 3.14
f66366b (origin/integration/pymepilot) docs(auth): record offline admin reset evidence
```

---

## 4. Lista exacta de pendientes manuales y bloqueos externos

Los siguientes puntos permanecen abiertos y no se reportan como completados (`AGENTS.md`, `docs/LIMITACIONES.md` y `evidencias/qa-final.md`):

1. **`CRM-01` — Capturas de navegador post-rediseño:** pendientes porque el host actual no tiene Chromium, Google Chrome ni Playwright instalado (`evidencias/qa-final.md`). Las pruebas automatizadas `AppTest` de Streamlit sí pasan dentro de `make ci`.
2. **`DAT-03 --apply` externo a Google Sheets:** solo se validó `--dry-run` (`historical` `552`, `synthetic` `7`, `all` `559`, `external_requests_sent = 0`) y `11 passed` en `tests/unit/test_import_sheets.py` con writer en memoria; la carga masiva requiere autorización explícita, `--spreadsheet-id`, `GOOGLE_SHEETS_ACCESS_TOKEN` y `--confirm-token`.
3. **Prueba manual en vivo con segunda cuenta real de Telegram (`TG-02` / `AC-13`):** el aislamiento de sesión se verificó en vivo mediante `/nuevo` y el bloqueo multi-actor en pruebas unitarias/Node (`93 passed`, `tests/security/test_confirmations.py`), faltando la prueba manual en vivo con una segunda cuenta real de Telegram.
4. **Propagación de actor/rol RBAC firmado hacia `n8n`:** la separación `admin`/`operator`/`viewer` opera hoy en Streamlit (`app/services/users.py`); los webhooks `n8n` autentican únicamente el token compartido `X-Pyme-Token` (documentado como mejora post-MVP en `docs/LIMITACIONES.md#mejoras-futuras-roadmap-post-mvp`).
5. **Ejecución cronometrada final de la demo (`<= 10 min`, `AC-37`):** guion disponible en `docs/DEMO.md` y Diapositiva 9 de `Presentacion.pdf`, pendiente de registro cronometrado final (`evidencias/demo-run.md`).
