# Verificación de cierre local REL-01

- **Fecha:** 2026-12-01 (`2026-12-02T01:48Z`)
- **Rama actual:** `feat/n8n-workflows`
- **Alcance:** Sincronización documental (`README.md`, `docs/LIMITACIONES.md`, `docs/MATRIZ_TRAZABILIDAD.md`, `TASKS.md`), verificación de gates locales (`make ci`), validación de workflows (`n8n 2.47.3`), revisión de escaneo de secretos (`evidencias/qa-final.md`) y estado Git local sin `git commit` ni `git push`.

---

## 1. Salidas reales de `make ci` y `validate_workflows.py`

Ejecutado tras actualizar `TASKS.md`, `docs/MATRIZ_TRAZABILIDAD.md`, `docs/LIMITACIONES.md` y `README.md`:

- **Comando:** `make ci && ./.tools/uv run python scripts/verification/validate_workflows.py --version 2.47.3` (exit `0`):
  - `./.tools/uv run ruff check .` -> `All checks passed!`
  - `./.tools/uv run ruff format --check .` -> `126 files already formatted`
  - `./.tools/uv run basedpyright` -> `0 errors, 0 warnings, 0 notes`
  - `./.tools/uv run pytest` -> `161 passed, 6 skipped in 13.30s` (los 6 omitidos corresponden a `tests/integration/test_technical_state.py` porque el contenedor PostgreSQL no es alcanzable desde el sandbox)
  - `./.tools/uv run --script scripts/verification/validate_sdd.py` -> `SDD validation passed for /home/johan/Proyecto-NLP`
  - `./.tools/uv run --script scripts/verification/validate_traceability.py` -> `Traceability validation passed for /home/johan/Proyecto-NLP`
  - `./.tools/uv run python scripts/verification/validate_workflows.py --version 2.47.3` -> `Workflow validation passed (4 workflows) for n8n 2.47.3`

---

## 2. Resumen del escaneo de secretos y archivos sensibles (`evidencias/qa-final.md`)

De acuerdo con la inspección registrada en `evidencias/qa-final.md` (cierre `QA-01`):

- **Cobertura:** `210` archivos rastreados (`git ls-files`) + `22` archivos nuevos sin ignorar (`181` archivos de texto legibles escaneados).
- **Patrones evaluados:** `sk-or-`, tokens Telegram (`\d{8,}:[A-Za-z0-9_-]{30,}`), bloques `PRIVATE KEY` y `GOCSPX-`.
- **Resultado:** `0` hallazgos de secretos. En `evidencias/tg02-e2e-sheets.md` se verificaron `0` PII (nombres personales, usernames, IDs numéricos de usuario/chat de Telegram o teléfonos).
- **Archivos locales fuera de Git:** `.env` rastreado = `False`; `.pymepilot_users.json` rastreado = `False`.

---

## 3. Estado Git local

### `git status --short`

```text
 M README.md
 M TASKS.md
 M docs/LIMITACIONES.md
 M docs/MATRIZ_TRAZABILIDAD.md
 M evidencias/tg02-e2e-sheets.md
?? Presentacion.pdf
?? evidencias/presentacion/
?? evidencias/qa-final.md
?? evidencias/release-check.md
?? evidencias/sheets-import.md
?? presentacion/
?? scripts/etl/import_sheets.py
?? scripts/seed/
?? tests/unit/test_import_sheets.py
?? tests/unit/test_presentation.py
```

### `git log --oneline -n 5`

```text
b30c430 (HEAD -> feat/n8n-workflows) style(auth): format manage_users.py for ruff python 3.14
f66366b (origin/integration/pymepilot) docs(auth): record offline admin reset evidence
1496762 feat(auth): add secure local admin password reset
ccf28df (origin/feat/n8n-workflows) docs(infra): record VS Code Dev Container verification evidence
96756ae docs: clean up stale repo references and mark INFRA-01 complete
```

---

## 4. Lista exacta de pendientes manuales y bloqueos externos

Los siguientes puntos permanecen abiertos y no se reportan como completados (`AGENTS.md`, `docs/LIMITACIONES.md` y `evidencias/qa-final.md`):

1. **`CRM-01` — Capturas de navegador post-rediseño:** pendientes porque el host actual no tiene Chromium, Google Chrome ni Playwright instalado (`evidencias/qa-final.md`). Las pruebas automatizadas `AppTest` de Streamlit sí pasan dentro de `make ci`.
2. **`DAT-03 --apply` externo a Google Sheets:** solo se validó `--dry-run` (`historical` `552`, `synthetic` `7`, `all` `559`, `external_requests_sent = 0`) y `11 passed` en `tests/unit/test_import_sheets.py` con writer en memoria; la carga masiva requiere autorización explícita, `--spreadsheet-id`, `GOOGLE_SHEETS_ACCESS_TOKEN` y `--confirm-token`.
3. **Prueba manual en vivo con segunda cuenta real de Telegram (`TG-02` / `AC-13`):** el aislamiento de sesión se verificó en vivo mediante `/nuevo` y el bloqueo multi-actor en pruebas unitarias/Node (`93 passed`, `tests/security/test_confirmations.py`), faltando la prueba manual en vivo con una segunda cuenta real de Telegram.
4. **Propagación de actor/rol RBAC firmado hacia `n8n`:** la separación `admin`/`operator`/`viewer` opera hoy en Streamlit (`app/services/users.py`); los webhooks `n8n` autentican únicamente el token compartido `X-Pyme-Token`.
5. **Re-ejecución viva de `tests/integration/test_technical_state.py` sobre la última revisión:** en el cierre `QA-01`, `PYME_REQUIRE_PG_INTEGRATION=1 ./.tools/uv run pytest tests/integration/test_technical_state.py -q` expiró tras `60s` esperando autorización del usuario para salir del sandbox (permanece la evidencia previa `6 passed` en `evidencias/sec01-postgres-concurrency.md` y `evidencias/dom02-trm-cache.md`).
6. **Ejecución cronometrada final de la demo (`<= 10 min`, `AC-37`):** guion disponible en `docs/DEMO.md` y Diapositiva 9 de `Presentacion.pdf`, pendiente de registro cronometrado final (`evidencias/demo-run.md`).
