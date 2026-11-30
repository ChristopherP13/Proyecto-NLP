# Evidencia TG-02 / N8N-03: Flujo E2E en vivo Telegram -> n8n -> PostgreSQL -> Google Sheets

Fecha de verificación: 2026-11-29 (UTC `2026-11-30T01:03Z`–`01:27Z`)  
Rama: `feat/n8n-workflows`  
Workflows activos en `n8n 2.47.3`:
- `PymePilot - Escritor Serializado Google Sheets (v1)` (`sMHdSCL55LVrEGL4`)
- `PymePilot - Ingreso Cliente Telegram Privado (v1)` (`erwCX9hJODELKXzd`)

## 1. Secuencia ejecutada en vivo (bot privado Telegram + Google Sheets sandbox)

1. **`/start` -> `register_customer` (`OP-7ad707b2-5ae9-485d-be72-e44131badd5c`):**
   - PostgreSQL: `state = succeeded`, `has_manifest = true`.
   - Google Sheets: registró fila activa en `Customers` (`CUS-OP-7ad707b2-5ae9-485d-be72-e44131badd5c`) y evento en `Audit`.
2. **`/nuevo` + solicitud de cotización (`AW-749`, 2 unidades, presupuesto `10000000 COP`):**
   - `Construir Propuesta Determinista` evaluó oferta activa `synthetic_demo`, aplicó TRM oficial vigente `3498.46 COP/USD` (`2026-11-28` a `2026-11-30`), calculó precio unitario `1.946.029 COP` y total `3.892.058 COP` (antes de impuestos), guardó `PROP-Q-mx2kgnaa-ff0cfika` en `pending_proposals` y envió el botón inline **`Confirmar cotización`**.
3. **Clic en `Confirmar cotización` -> `quote` (`OP-54bfa8d8-dc99-4da7-92ef-bc984dd6bc9a`):**
   - PostgreSQL: `state = succeeded`, `has_manifest = true`.
   - Google Sheets (leído vía `/webhook/v1/admin/read`):
     - `Quotes`: `total = 1`, `QUO-OP-54bfa8d8-dc99-4da7-92ef-bc984dd6bc9a`.
     - `QuoteDetails`: `total = 1`, `QUO-OP-54bfa8d8-dc99-4da7-92ef-bc984dd6bc9a`.
     - `Audit`: evento aplicado para `quote`.
   - Bot de Telegram emitió el botón separado **`Confirmar pedido`**.
4. **Clic en `Confirmar pedido` -> `order` (`OP-a55d02a9-b231-4bea-b53f-f94ebf2d34ee`):**
   - PostgreSQL: `state = succeeded`, `has_manifest = true`.
   - Google Sheets (leído vía `/webhook/v1/admin/read`):
     - `Orders`: `total = 1` (`ORD-OP-a55d02a9-b231-4bea-b53f-f94ebf2d34ee`, vinculada a `QUO-OP-54bfa8d8-dc99-4da7-92ef-bc984dd6bc9a`).
     - `OrderDetails`: `total = 1`, `ORD-OP-a55d02a9-b231-4bea-b53f-f94ebf2d34ee`.
     - `OrderStatusHistory`: `total = 1`, `ORD-OP-a55d02a9-b231-4bea-b53f-f94ebf2d34ee`.
     - `Audit`: `total = 5`, último `operation_id = OP-a55d02a9-b231-4bea-b53f-f94ebf2d34ee`.

## 2. Privacidad y aislamiento verificados
- Ningún ID numérico de usuario/chat de Telegram ni credencial fue registrado en esta evidencia.
- Costos internos (`internal_cost_total`, `unit_cost`), `supplier_id`, margen y utilidad quedaron excluidos de las respuestas públicas de Telegram y almacenados únicamente en las pestañas administrativas correspondientes.
