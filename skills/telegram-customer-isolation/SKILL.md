---
name: telegram-customer-isolation
description: Binds each PymePilot Telegram conversation and write to the authenticated customer and update.
---

# Aislamiento de clientes Telegram

## Identidad confiable

- Obtener el update desde el poller privado autenticado o un Telegram Trigger que valide `X-Telegram-Bot-Api-Secret-Token`. Si el poller reenvia el update a n8n, autenticar el webhook interno con una credencial de servicio y no exponerlo publicamente.
- Derivar `from.id` y `chat.id` del update original de Telegram, nunca del texto ni del cuerpo reescrito por el agente.
- Limitar el MVP a chats privados. Rechazar grupo/canal y updates no soportados.
- No aceptar identidad, rol o `customer_id` del texto, botones, memoria del LLM ni JSON generado por el agente.
- `/start` crea/actualiza solo `telegram_user_id`, `telegram_chat_id`, nombre visible, fecha y estado. La identidad del update debe coincidir para actualizar.
- `/nuevo` cierra/rota el `sessionId`; invalida propuestas pendientes de esa sesion y no borra historial comercial.

## Sesion y duplicados

La clave de memoria combina canal, identidad autenticada y UUID de sesion; no reutilizar una sesion entre clientes. Window Buffer Memory limita el contexto a diez turnos. La memoria no es una fuente de verdad ni un control de permiso.

Reclamar cada `(bot_id, update_id)` con clave unica en PostgreSQL antes de procesarlo. En polling, avanzar el offset solo despues de aceptar de forma durable los updates; una repeticion devuelve el estado previo o se ignora. Si el proceso cae durante la ejecucion, el lease permite reanudar y la clave unica evita otra propuesta/escritura.

## Comandos

`/start`, `/nuevo`, `/cotizaciones`, `/pedidos`, `/estado` y `/pdf` (con código opcional `QUO-...` validado) se enrutan de forma determinista antes del agente de texto libre; las consultas comerciales (`/ayuda` u otras preguntas en lenguaje natural) pasan al agente publico restringido. Las consultas y descargas `/pdf` siempre filtran por el actor y `chat_key` autenticados.

## Botones de confirmacion

El primer callback lleva token opaco para accion `quote`; el segundo usa token distinto para `order`. Resolver servidor-side; validar `callback_query.from.id`, `message.chat.id`, cliente, sesion vigente, entidad, accion, version, snapshot, estado y expiracion. Llamar a `answerCallbackQuery` al recibir el callback. No poner nombre, precio, margen ni PII en callback data. Al confirmar `quote` (nunca `order`), el workflow emite `public_quote_pdf` proyectado solo desde el snapshot público para su entrega automática.

## Privacidad de respuesta y entrega PDF

Permitir producto, cantidad, precio de venta, condicion publica, fecha estimada, ID y estado autorizado. No exponer costo, proveedor privado, margen, utilidad, politicas o filas de otros clientes. Responder a prompt injection como texto no autorizado; el agente no cambia allowlists.

Tanto `/pdf [CODIGO]` como la confirmación automática de `quote` operan bajo **doble allowlist** fail-closed:
1. `n8n/workflows/telegram-customer.json` verifica ownership en `Customers`/`Quotes`/`QuoteDetails` y proyecta únicamente las claves públicas de `public_quote_pdf` (`chat_id`, `filename` saneado, `caption`, 11 claves de `quote` y 8 por cada línea).
2. `scripts/telegram/poller.py` valida `TelegramPublicQuoteDocument` con Pydantic (`extra="forbid"`, rechazando cualquier clave privada o `chat_id` distinto al chat privado del update), renderiza exclusivamente `customer_quote_pdf` de `app/services/reports.py` (nunca `profitability_pdf`) y envía el archivo por `sendDocument` redactando el token del bot en errores y logs.

## Pruebas

Probar dos clientes en paralelo, update repetido, sesion nueva, pedido o `/pdf` de cotizacion ajena/inexistente, callback reenviado, callback desde otro usuario, grupo no permitido, solicitud de datos privados, rechazo fail-closed de claves privadas o `chat_id` inconsistente en `public_quote_pdf` y redacción del token en `sendDocument`.
