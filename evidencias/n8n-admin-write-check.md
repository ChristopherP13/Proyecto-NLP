# Evidencia N8N-01: contratos v1 y verificación en vivo de `/webhook/v1/admin/write`

- **Fecha:** 2026-11-29
- **Contratos JSON Schema:**
  - `contracts/v1/admin-read.schema.json`
  - `contracts/v1/admin-chat.schema.json`
  - `contracts/v1/admin-write.schema.json`
- **Endpoint probado:** `POST http://127.0.0.1:5678/webhook/v1/admin/write` (instancia local `n8n` `2.47.3`, sin escrituras en Google Sheets)

## Casos ejecutados en vivo

1. **Sin `X-Pyme-Token`:** `HTTP 401` — `errorCode = UNAUTHORIZED`.
2. **Transición inválida (`update_order_status` `confirmed -> delivered`):** `HTTP 422` — `errorCode = INVALID_STATE_TRANSITION`.
3. **Commit sin confirmación explícita (`mode="commit"`, `confirmed=false`):** `HTTP 422` — `errorCode = CONFIRMATION_REQUIRED`.
4. **Preview válido (`upsert_supplier`, `target_id="QA-N8N01-SUP"`):** `HTTP 200` — `status = proposal_ready`, `requiresConfirmation = true`, `previewId = PRV-...` persistido temporalmente en PostgreSQL.
5. **Commit con payload alterado respecto al preview:** `HTTP 409` — `errorCode = PREVIEW_MISMATCH` (rechazado por `reserve_admin_write` antes de invocar `sheets-writer`).
6. **Limpieza:** registro temporal `QA-N8N01-SUP` eliminado de `admin_write_previews` en `proyecto-nlp-postgres-1`.
