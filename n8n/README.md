# Workflows de n8n para PymePilot AI

Los JSON versionados de esta carpeta se exportan **sin credenciales embebidas**, sin IDs privados de hojas de cálculo, sin tokens ni URLs públicas, y con `active: false`. Cada workflow conserva un `id` estable para que una reimportación actualice el registro existente en lugar de crear un duplicado.

## Archivos incluidos

1. `n8n/workflows/sheets-writer.json` — **PymePilot - Escritor Serializado Google Sheets (v1)**
   Recibe exclusivamente `{ "operation_id": "OP-…" }`. Carga la intención de PostgreSQL, reclama `writer_lease`, resuelve IDs y encabezados de pestañas permitidas (`Quotes`, `QuoteDetails`, `Orders`, `OrderDetails`, `OrderStatusHistory`, `Customers`, `Suppliers`, `SupplierOffers`, `Audit`), guarda el manifiesto y envía un único `spreadsheets.batchUpdate`. Un reintento de la misma operación armada solo relee las filas del manifiesto completo, sin reenviar el batch.
2. `n8n/workflow.json` — **PymePilot - Admin Chat y CRM API (v1)**
   Contiene dos ramas:
   - **Rama A (`POST /webhook/v1/admin/chat`):** validación de token/contrato, Agente ReAct (`temperature: 0`), Window Buffer Memory (`k=10`), 5 herramientas de lectura sobre Sheets, consulta TRM oficial en `datos.gov.co` y `Motor_Comercial_Determinista` en JavaScript.
   - **Rama B (`POST /webhook/v1/admin/write`):** `preview` guarda `preview_id`, hash y payload validado; `commit` exige `confirmed: true` y el mismo actor de servicio, sesión, acción, destino, versión y payload antes de vencer. Una sola transacción consume el preview y devuelve el mismo ID ante replay válido.
3. `n8n/workflows/telegram-customer.json` — **PymePilot - Ingreso Cliente Telegram Privado (v1)**
   Webhook interno para el poller privado (`POST /webhook/v1/internal/telegram/update`). Deduplica `(bot_id, update_id)` en PostgreSQL, atiende `/start` (autorregistro idempotente en `Customers` vía `sheets-writer`), `/nuevo` (rotación de sesión e invalidación de pendientes), `/cotizaciones`, `/pedidos` y `/estado` (consulta determinista con ownership, historial `OrderStatusHistory` y allowlist pública), separa callbacks `quote` y `order`, protege al LLM público (`Leer_Catálogo_Público` y `Consultar_TRM_Pública`), evalúa ofertas activas de forma determinista fuera del LLM (`Construir Propuesta Determinista`) para emitir el botón `Confirmar cotización` -> `Confirmar pedido`, y aplica allowlist/formato HTML en la salida. Por privacidad, desactiva el guardado de cuerpos de ejecución (`saveDataSuccessExecution: "none"`, `saveDataErrorExecution: "none"`).
4. `n8n/workflows/admin-crm-read.json` — **PymePilot - Admin CRM Read (v1)**
   Consulta administrativa estructurada de solo lectura (`POST /webhook/v1/admin/read`), autenticada con `X-Pyme-Token`; contrato en `contracts/v1/admin-read.schema.json` (`$defs.request` y `$defs.response`). Filtra y pagina en n8n, con máximo 100 elementos por página y 10.000 filas por pestaña. La lectura completa ocurre antes de aplicar ese límite; para hojas mayores se necesita otra estrategia. No usa el LLM ni permite escribir.

## Orden de importación en n8n (`2.47.3`)

1. Aplica `n8n/postgres/001_technical_state.sql`, `002_write_intents.sql`, `003_trm_cache.sql` y `004_customer_registration.sql` en la base técnica. Los previews y operaciones antiguos sin intención no son ejecutables.
2. Importa primero `n8n/workflows/sheets-writer.json`.
3. Importa `n8n/workflow.json`, `n8n/workflows/telegram-customer.json` y `n8n/workflows/admin-crm-read.json`. Los invocadores apuntan al ID estable del escritor. Conserva `active: false` durante la configuración.

## Contratos de escritura

- `update_order_status`: `payload` contiene `previous_status` y `new_status`. El escritor valida la transición y el estado actual en `Orders`.
- `upsert_supplier`: requiere `nombre`, `status` (`active|inactive`); admite `pais` (ISO alfa-2), `currency_code` (`COP|USD`) y `contacto`.
- `upsert_offer`: requiere `supplier_id`, `product_id`, `unit_cost` (decimal en cadena), `source_currency` (`COP|USD`), `offer_status` (`active|inactive`), `min_qty`, `valid_from` y `valid_to` (fechas ISO). Admite `max_qty`, `lead_days`, `warranty_months` y `availability` enteros. El escritor comprueba las referencias en Sheets.
- Para las tres acciones, `target_version` empieza en `1` y es uno más que el número de operaciones aplicadas de esa acción para ese destino en `Audit`. Un preview no sustituye la comprobación de versión en el escritor. No se aceptan campos extra, fórmulas, pestañas ni rangos provenientes del cliente.
- El callback cliente exige una sesión Telegram abierta y una propuesta almacenada con el hash del token opaco, actor/chat, versión y vencimiento. `quote` espera un snapshot comercial calculado por el servidor: `customer_id`, `currency_code` (`COP`), `sale_total`, `business_date`, `valid_until`, `tax_treatment` y `lines`. Cada línea requiere `product_id`, `supplier_id`, `offer_id`, `quantity`, `source_unit_cost`, `source_currency`, `sale_unit_price`, `sale_currency`, `subtotal`, `lead_days` y `source`; se admiten los campos financieros/TRM opcionales y `estimated_delivery`. Las líneas USD requieren respaldo TRM vigente. El escritor comprueba el propietario, el proveedor y la oferta vigente en Sheets y no recalcula ni cambia precios.
- La propuesta `order` usa un token distinto, el mismo snapshot y `source_hash` de la cotización y un `quote_id` adicional. Solo puede reservar `order:<quote_id>` tras el éxito durable de esa cotización; el escritor también verifica su manifiesto en Sheets. `QuoteDetails` y `OrderDetails` necesitan el encabezado `operation_id` de sus esquemas CSV. En `telegram-customer.json`, `Construir Propuesta Determinista` evalúa ofertas activas y políticas en Sheets para emitir el botón `Confirmar cotización`, y `Registrar Propuesta Pedido` / `Enviar Confirmación con Botón Pedido` emiten el botón separado `Confirmar pedido` tras aceptar la cotización.
- Un fallo de transporte queda `uncertain`; invocar el mismo ID permite conciliar por lectura. Si las filas faltan, el estado sigue incierto; si son parciales, duplicadas o discordantes, la operación queda `quarantined`. Las operaciones en cuarentena requieren revisión; no se debe recrear el preview para forzar un envío.

## Credenciales y variables manuales (nunca en Git)

Consulta la guía completa paso a paso por integrante (`.env`, OpenRouter, Google Cloud OAuth2 + formato de Google Sheets, PostgreSQL, Telegram y reinicio seguro) en [docs/CONFIGURACION_APIS.md](../docs/CONFIGURACION_APIS.md).

Asigna manualmente en cada nodo después de importar:
- **OpenRouter API:** nodos `OpenRouter Chat Model Admin` y `OpenRouter Público (T=0)` (modelo `nvidia/nemotron-3.5-super-vl:free`, temperatura `0`).
- **Google Sheets OAuth2 API:** herramientas `Leer_*_Sheets`, `Leer_Catálogo_Público`, `Leer Metadata y Filas Sheets`, `Ejecutar Batch Google Sheets`, `Leer Historial Cliente Sheets`, `Leer Datos Comerciales Propuesta` y `Read Google Sheet` del workflow CRM.
- **Postgres:** nodos de `admin_write_previews`, `operations`, `writer_lease`, `telegram_updates`, `sessions`, `pending_proposals` y `reserve_customer_registration` (requiere las tablas y funciones técnicas de `001..004`).
- **Telegram API:** nodos `Responder AnswerCallbackQuery`, `Notificar Rechazo Callback`, `Enviar Confirmación Cliente`, `Enviar Confirmación con Botón Pedido`, `Enviar Nueva Sesión Telegram`, `Enviar Bienvenida Telegram`, `Enviar Respuesta Cliente` y `Enviar Propuesta Cotización`.

Variables de entorno usadas por los nodos (`$env.*` en el contenedor n8n, definidas en `.env` local):
- `GOOGLE_SHEETS_SPREADSHEET_ID`
- `PYME_N8N_SERVICE_TOKEN`
- `TELEGRAM_INTERNAL_TOKEN`

## Validación local

```bash
./.tools/uv run python scripts/verification/validate_workflows.py --version 2.47.3
docker run --rm --entrypoint node -v "$PWD":/work -w /work n8nio/n8n:2.47.3 --test \
  tests/unit/workflow_commercial.test.mjs \
  tests/unit/workflow_auth.test.mjs \
  tests/unit/workflow_writer.test.mjs \
  tests/unit/workflow_crm_read.test.mjs
```

Con el PostgreSQL local inicializado con `001_technical_state.sql`, prueba las migraciones y transiciones sin conservar cambios (o ejecuta la suite viva `PYME_REQUIRE_PG_INTEGRATION=1 ./.tools/uv run pytest tests/integration/test_technical_state.py -q`):

```bash
set -o pipefail
{ printf 'BEGIN;\n'; for script in n8n/postgres/002_write_intents.sql n8n/postgres/003_trm_cache.sql n8n/postgres/004_customer_registration.sql tests/verification/write_intents.sql; do tee < "$script"; done; printf '\nROLLBACK;\n'; } \
  | docker compose exec -T postgres sh -c 'psql -X -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```
