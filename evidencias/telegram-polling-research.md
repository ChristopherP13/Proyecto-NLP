# Investigacion de ingress privado para Telegram

Fecha de consulta: 2026-11-26. Consultas solo GET a documentacion oficial; no se accedio a token de bot ni se hicieron llamadas al Bot API.

## Hechos de Telegram Bot API

- `getUpdates` recibe updates con long polling; short polling es solo para pruebas.
- Webhook saliente y `getUpdates` son mutuamente excluyentes.
- `offset` mayor que el mayor `update_id` confirma los updates previos. La API recomienda recalcularlo despues de cada respuesta para evitar repetir updates.
- `allowed_updates` puede filtrar mensajes y `callback_query`; al recibir una callback se debe llamar `answerCallbackQuery`.
- Para volver desde webhook a polling se usa `deleteWebhook`; `drop_pending_updates` es opcional y no se activa por defecto.
- El token del bot forma parte del path URL (`/bot<TOKEN>/...`), por lo que no debe quedar en logs, workflow JSON ni URL literal exportada.

Fuentes: https://core.telegram.org/bots/api/methods/getupdates, https://core.telegram.org/bots/api/methods/deletewebhook, https://core.telegram.org/bots/api/methods/answercallbackquery y https://core.telegram.org/bots/api#making-requests.

## Hechos de n8n y decision de arquitectura

Telegram Trigger se configura como webhook; no ofrece polling. Para mantener puertos privados se plantea un sidecar de transporte que ejecuta `getUpdates` saliente y reenvia updates al webhook interno autenticado de n8n. El sidecar no interpreta intención ni escribe negocio. n8n conserva identidad, deduplicación, memoria, permisos, confirmaciones y respuestas.

El HTTP Request node permite autenticación predefinida o credenciales genéricas, pero no se asume que una credencial Telegram inyecte el token al path URL de `getUpdates`. El sidecar maneja esa URL como dato secreto y la sanea antes de generar logs. Esta topología es solo diseño: no se ha instalado, conectado a Telegram ni probado con credencial.

Fuentes: https://docs.n8n.io/integrations/builtin/trigger-nodes/n8n-nodes-base.telegramtrigger/, https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.httprequest/ y https://core.telegram.org/bots/api.
