# Evidencia TG-01: Poller privado saliente e integración viva de Telegram

Fecha: 2026-11-29  
Componentes verificados:
- [poller.py](file:///home/johan/Proyecto-NLP/scripts/telegram/poller.py)
- [docker-compose.yml](file:///home/johan/Proyecto-NLP/docker-compose.yml) (servicio `telegram-poller` bajo `--profile telegram`)
- [telegram-customer.json](file:///home/johan/Proyecto-NLP/n8n/workflows/telegram-customer.json)
- [test_telegram_poller.py](file:///home/johan/Proyecto-NLP/tests/unit/test_telegram_poller.py)
- [workflow_auth.test.mjs](file:///home/johan/Proyecto-NLP/tests/unit/workflow_auth.test.mjs) y [workflow_writer.test.mjs](file:///home/johan/Proyecto-NLP/tests/unit/workflow_writer.test.mjs)

## 1. Controles verificados con `MockTransport` y pruebas unitarias (`14 passed`)

1. **Preflight y exclusividad con webhook:** `getMe` resuelve `bot_id`; `getWebhookInfo` falla en cerrado (`ActiveWebhookError`) si hay webhook activo, salvo autorización explícita `--delete-webhook` (`drop_pending_updates=false`).
2. **Despacho ordenado y avance durable de cursor:** los updates se ordenan por `update_id`, se reenvían a `POST http://n8n:5678/webhook/v1/internal/telegram/update` con `X-Telegram-Internal-Token` y solo avanzan `offset = update_id + 1` tras aceptación (`200`) o rechazo permanente (`403 PRIVATE_CHAT_ONLY`).
3. **Resiliencia y reanudación tras caída:** ante fallo en el update N, detiene el lote y conserva `offset` antes de ese update; un nuevo `TelegramPoller` retoma desde el cursor persistido (`0o600`).
4. **Redacción y aislamiento:** bloquea URLs públicas (`app.github.dev`, hosts externos), aplica `RedactTokenFilter` + supresión `WARNING` sobre `httpx2`/`httpcore2` y aplica bloqueo `flock` de instancia única.
5. **Compose schema:** `docker compose --profile app --profile telegram config -q` validado con código `0` (sin puertos publicados ni acceso directo a `database`).

## 2. Prueba controlada en vivo contra Telegram Bot API (2026-11-29)

Ejecución real con bot de pruebas privado (`proyecto-nlp-telegram-poller-1` -> `proyecto-nlp-n8n-1` `v2.47.3` -> `postgres` `17.7`), sin publicar webhooks ni guardar tokens o identidades personales:
- **Preflight y limpieza de logs:** `Telegram poller preflight OK` verificado contra Bot API sin imprimir rutas `/bot<TOKEN>` en los logs de `telegram-poller`.
- **Ingreso, comandos y dedupe PostgreSQL:** recepción y despacho en vivo de `/start`, `/ayuda`, `/pedidos` y `/nuevo`, con registro único `(bot_id, update_id)` en `telegram_updates`.
- **Rotación real de sesión (`/nuevo`):** comprobadas 3 sesiones independientes sucesivas en PostgreSQL (`sessions`), cierre automático de la sesión previa al ejecutar `/nuevo` y aislamiento verificado en chat vivo (`"No hay una conversación previa en este hilo; esta es nuestra primera interacción"`).
- **Grounding y privacidad en vivo:** el agente público consultó en tiempo real `Products` (gama Mountain-100..500) y la TRM oficial Socrata (`3498.46 COP`, vigente 28–30 nov 2026), bloqueó solicitudes de `supplier_id`, margen y costo interno (`[campo-restringido]`) y rechazó crear registros mediante confirmación libre en texto (`"confirmo"`).
- **Endurecimiento posterior a la prueba en vivo:**
  - Corrección de referencias `.item.json` -> `.first().json` y fallback seguro en `Agente Comercial Público` tras detectar `No prompt specified` en llamadas con herramientas.
  - Redacción selectiva de IDs (`actorKey`, `chatKey`, `botId`) en lugar de enmascarar montos numéricos de presupuesto COP (`3000000`, `10000000`), cubierta en `workflow_auth.test.mjs`.
  - Conversión determinista de Markdown a HTML limpio para Telegram (`parse_mode: "HTML"`, `appendAttribution: false`, eliminación de `<>&`), cubierta en `workflow_writer.test.mjs` (`89 passed` suite Node).

## 3. Alcance aún pendiente

- Ejecución end-to-end en vivo de la doble confirmación por botones inline (`Confirmar cotización` -> `Confirmar pedido`) con registro en Google Sheets sandbox, condicionada al cliente autorizado en `Customers`, ofertas activas en `SupplierOffers` y la autorización de escritura sandbox (`TG-02` / `N8N-03`).
