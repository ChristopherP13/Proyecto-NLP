# Workflows de n8n para PymePilot AI

Los JSON versionados de esta carpeta se exportan **sin credenciales embebidas**, sin IDs privados de hojas de cálculo, sin tokens ni URLs públicas, y con `active: false`.

## Archivos incluidos

1. `n8n/workflows/sheets-writer.json` — **PymePilot - Escritor Serializado Google Sheets (v1)**
   Sub-workflow reutilizable que reclama la clave idempotente y `writer_lease` en PostgreSQL, envía un único `spreadsheets.batchUpdate` a Google Sheets y reconcilia estados inciertos releyendo la pestaña `Audit` sin repetir escrituras a ciegas.
2. `n8n/workflow.json` — **PymePilot - Admin Chat y CRM API (v1)**
   Contiene dos ramas:
   - **Rama A (`POST /webhook/v1/admin/chat`):** validación de token/contrato, Agente ReAct (`temperature: 0`), Window Buffer Memory (`k=10`), 5 herramientas de lectura sobre Sheets, consulta TRM oficial en `datos.gov.co` y `Motor_Comercial_Determinista` en JavaScript.
   - **Rama B (`POST /webhook/v1/admin/write`):** flujo en dos pasos `preview` (genera `preview_id`, hash SHA-256 y guarda en PostgreSQL) y `commit` (exige `confirmed: true`, revalida hash/versión/expiración, consume el preview e invoca al escritor serializado).
3. `n8n/workflows/telegram-customer.json` — **PymePilot - Ingreso Cliente Telegram Privado (v1)**
   Webhook interno para el poller privado (`POST /webhook/v1/internal/telegram/update`). Deduplica `(bot_id, update_id)` en PostgreSQL, separa callbacks `quote` y `order`, rota sesión con `/nuevo`, protege al LLM público y aplica allowlist de salida. Por privacidad, desactiva el guardado de cuerpos de ejecución (`saveDataSuccessExecution: "none"`, `saveDataErrorExecution: "none"`).

## Orden de importación en n8n (`2.47.3`)

1. Importa primero `n8n/workflows/sheets-writer.json`.
2. Importa `n8n/workflow.json` y `n8n/workflows/telegram-customer.json`.
3. En `PymePilot - Admin Chat y CRM API (v1)` (nodo **Invocar Escritor Serializado**) y en `PymePilot - Ingreso Cliente Telegram Privado (v1)` (nodo **Invocar Escritor Comercial**), selecciona el workflow **PymePilot - Escritor Serializado Google Sheets (v1)** ya importado en tu instancia.

## Credenciales y variables manuales (nunca en Git)

Consulta la guía completa paso a paso por integrante (`.env`, OpenRouter, Google Cloud OAuth2 + formato de Google Sheets, PostgreSQL, Telegram y reinicio seguro) en [docs/CONFIGURACION_APIS.md](../docs/CONFIGURACION_APIS.md).

Asigna manualmente en cada nodo después de importar:
- **OpenRouter API:** nodos `OpenRouter Chat Model Admin` y `OpenRouter Público (T=0)` (modelo `nvidia/nemotron-3.5-super-vl:free`, temperatura `0`).
- **Google Sheets OAuth2 API:** herramientas `Leer_*_Sheets`, `Releer Auditoría Sheets` y `Ejecutar Batch Google Sheets`.
- **Postgres:** nodos de `admin_write_previews`, `operations`, `writer_lease`, `telegram_updates`, `sessions` y `pending_proposals` (requiere las tablas técnicas de `SEC-01`).
- **Telegram API:** nodos `Responder AnswerCallbackQuery`, `Notificar Rechazo Callback`, `Enviar Confirmación Cliente`, `Enviar Nueva Sesión Telegram` y `Enviar Respuesta Cliente`.

Variables de entorno usadas por los nodos (`$env.*` en el contenedor n8n, definidas en `.env` local):
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `PYME_N8N_SERVICE_TOKEN`
- `TELEGRAM_INTERNAL_TOKEN`

## Validación local

```bash
./.tools/uv run --script scripts/verification/validate_workflows.py --version 2.47.3
```
