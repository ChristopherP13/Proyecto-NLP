---
name: n8n-webhook-contract
description: Define and verifies the versioned PymePilot HTTP contracts between Streamlit, Telegram workflows and n8n.
---

# Contratos de webhook PymePilot

## Usar cuando

Se agregue un webhook administrativo, una respuesta del agente, una operacion de CRM o un workflow que conecte canales con n8n.

## Reglas

1. El chat administrativo recibe `sessionId` estable y `chatInput`; toda respuesta mantiene `output` como texto.
2. Los contratos versionados añaden `schemaVersion`, `requestId`, `status`, `data`, `evidence` y `requiresConfirmation` cuando aplica.
3. Publicar rutas bajo `/webhook/v1/...` (`/webhook/v1/admin/read`, `/webhook/v1/admin/chat`, `/webhook/v1/admin/write`, `/webhook/v1/internal/telegram/update`); `/webhook-test/...` solo se usa mientras se escucha una prueba.
4. Streamlit llama a `http://n8n:5678`, nunca a `localhost` del contenedor ni a un enlace público de Codespaces.
5. El webhook admin autentica una credencial de servicio (`X-Pyme-Token`). No aceptar `actor_role` ni identidad desde el body como prueba de permiso.
6. Contratos `admin` y `customer` tienen schemas, herramientas y allowlists separados (`contracts/v1/admin-read.schema.json`, `admin-chat.schema.json`, `admin-write.schema.json`).
7. IDs son opacos; moneda se acompaña de codigo ISO; dinero se codifica como cadena decimal; fechas son UTC ISO 8601.
8. Errores conservan codigo estable y `requestId`; no incluir token, prompt privado ni secretos en mensajes de error.
9. Una escritura admin tiene dos llamadas: `preview` devuelve `previewId`, expiracion y hash de parametros; `commit` envia `preview_id`, `confirmed: true` y los parámetros exactos (`admin_session`, `action`, `target_id`, `target_version`, `payload`) junto con `X-Pyme-Token` server-side. n8n y PostgreSQL vuelven a resolver y validar accion/target/version/hash.
10. Los callbacks cliente son acciones distintas `quote` y `order`. Cada token se liga al actor autenticado, chat, sesion, accion, snapshot y expiracion.

## Estados de respuesta

Usar `proposal_ready`, `insufficient_data`, `confirmed`, `rejected`, `expired`, `conflict` o `error` segun la operacion. `requiresConfirmation=true` implica que todavia no se ha escrito una cotizacion ni pedido confirmado.

El primer callback `quote` crea una cotizacion aceptada; el callback separado `order` crea el pedido. `sessionId` no es credencial y no sustituye actor/propietario derivado del canal.

## Errores frecuentes

- `404`: webhook no publicado, path incorrecto o se uso `/webhook-test/`.
- `401/403`: credencial interna ausente/incorrecta o actor no autorizado.
- `409`: replay, version obsoleta, operacion ya procesada o conflicto de escritura.
- `422`: entrada valida en JSON pero incompatible con reglas comerciales.
- Timeout de Sheets: estado incierto; reconciliar por `operation_id`, no repetir un append a ciegas.

## Verificacion

Validar cada request y response contra `contracts/v1/`. Importar el JSON en n8n `2.47.3`, publicar solo en entorno autorizado, llamar URL de produccion y conservar request/response saneados en `evidencias/`.
