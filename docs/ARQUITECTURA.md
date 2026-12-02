# Arquitectura de PymePilot AI

## Vista de despliegue

```mermaid
flowchart LR
  Browser[Administrador] -->|Sesion privada| Streamlit[Streamlit CRM]
  Streamlit -->|HTTP: http://n8n:5678/webhook/v1/admin/...| Admin[n8n API administrativa]
  Telegram[Telegram Bot API] -->|getUpdates, HTTPS saliente| Poller[Poller privado]
  Poller -->|POST interno autenticado| Customer[n8n ingreso cliente]
  Admin --> AdminAgent[Agente admin, OpenRouter T=0]
  Customer --> PublicAgent[Agente cliente, OpenRouter T=0]
  AdminAgent -->|Lectura privada autenticada| Sheets[(Google Sheets)]
  PublicAgent -->|Lectura solo allowlist| Sheets
  Customer --> Tech[(PostgreSQL tecnico)]
  Admin --> Tech
  Writer[n8n escritor serializado] -->|Batch API y operation_id| Sheets
  Writer --> Tech
  Customer --> Telegram
```

En Docker Compose, `postgres` y `n8n` comparten la red interna `database`, mientras `n8n`, `workspace`, `streamlit` (`--profile app`) y `telegram-poller` (`--profile telegram`) se comunican por la red `egress`. Ni Streamlit ni `telegram-poller` acceden directamente a PostgreSQL; PostgreSQL no publica puerto en el host. Streamlit se conecta por el nombre de servicio `n8n` (`http://n8n:5678/webhook/v1/admin`), no por `localhost` ni por el proxy publico de Codespaces. El editor n8n y las rutas administrativas no se exponen publicamente.

## Limites de confianza

| Zona | Puede leer | Puede escribir | Identidad |
|---|---|---|---|
| Cliente Telegram | Catalogo, disponibilidad permitida, sus cotizaciones/pedidos y condiciones publicas | Cotizacion tras boton `quote`; pedido tras boton `order` ligado a la cotizacion aceptada | `from.id`/`chat.id` del update autenticado y clave de deduplicacion |
| Admin Streamlit | Registros comerciales y campos internos permitidos al administrador | Proveedor/oferta, estado de pedido y acciones internas tras preview/confirmacion | Credencial admin local y credencial de servicio hacia n8n |
| Agente publico | Solo la proyeccion publica devuelta por herramientas | Ninguna escritura directa | La identidad se inyecta desde el workflow, nunca desde el LLM |
| Agente administrativo | Datos internos necesarios para la pregunta | Ninguna escritura directa | Webhook admin autenticado |
| PostgreSQL | Estado tecnico: sesiones, tokens hash, update IDs, leases, propuestas pendientes y operaciones | Claims e idempotencia tecnica | Usuario interno de servicio |
| Google Sheets | Fuente de verdad comercial | Escrituras solo por n8n writer | Credencial Google configurada fuera de Git |

## Flujos

### Solicitud y cotizacion publica

1. El ingreso identifica el canal/actor y reclama `(bot_id, update_id)` en PostgreSQL.
2. El workflow obtiene la sesion vigente y entrega al modelo solo texto necesario, sin IDs de Telegram ni filas privadas.
3. La herramienta de lectura consulta Sheets y devuelve datos de catalogo/stock; el motor determinista convierte moneda, valida oferta, margen, presupuesto, cantidad y fecha.
4. Si falta evidencia o una restriccion no se puede cumplir, se pregunta o se responde `insufficient_data`.
5. Una propuesta tecnica fija snapshot, hash, version, caducidad y token de un solo uso.
6. El primer boton confirma la cotizacion. La segunda confirmacion confirma el pedido. Ningun texto afirmativo generico autoriza escritura. Al confirmar una cotizacion (`quote`) o al ejecutar `/pdf [CODIGO]`, n8n devuelve el payload `public_quote_pdf` estrictamente proyectado por allowlist; el poller privado (`scripts/telegram/poller.py`) valida el esquema con `extra="forbid"` y coincidencia exacta con el `chat_id` privado entrante, renderiza localmente `customer_quote_pdf` (nunca el informe interno) y lo entrega al cliente mediante `sendDocument`.

### CRM administrativo

Streamlit carga cada vista desde contratos n8n autenticados. Los formularios muestran el payload y requieren confirmacion local; n8n vuelve a autenticar, validar la accion y revalidar datos comerciales. Asistente y evidencia administrativa son independientes del agente cliente.

### Escritura y reconciliacion

PostgreSQL reclama una idempotency key semantica y un lease serializa al escritor. n8n construye filas con IDs estables y manda un solo `spreadsheets.batchUpdate` por operacion, incluyendo cabecera, detalles e historial que correspondan. Sheets documenta atomicidad de las requests dentro de ese batch; PostgreSQL no comparte la transaccion. Ante timeout se reconcilian todos los IDs del manifiesto; una escritura incompleta o duplicada queda en cuarentena y no se notifica como exito.

## Identificadores

- `sessionId`: identificador opaco por canal/actor/sesion; no autentica.
- `requestId`: correlaciona una consulta HTTP con la ejecucion n8n.
- `proposal_id` / `previewId` y `version`: fijan una cotizacion pendiente o vista previa administrativa y su snapshot.
- `quote_id`/`order_id`: IDs comerciales estables guardados en Sheets.
- `operation_id`: enlaza el claim tecnico, todas las filas de la batch y la auditoria.
- `update_id`: deduplicado junto con `bot_id` antes de realizar efectos secundarios.

## Versiones y credenciales

n8n `2.47.3`, imagen `n8nio/n8n:2.47.3` fijada por digest. PostgreSQL `17.7-alpine` fijado por digest. Python del CRM y dependencias se fijan en `pyproject.toml`/`uv.lock`; `app/requirements.txt` se exporta del lock. Credenciales OpenRouter y Google se configuran manualmente en n8n. El token Telegram queda en secretos runtime del poller y credencial n8n de salida. Ningun workflow exportado contiene IDs de credencial de otra instancia ni secretos.

El funcionamiento real del modelo, Google Sheets y Telegram requiere credenciales. La demo usa polling privado saliente (`scripts/telegram/poller.py` bajo `--profile telegram`) para evitar publicar un endpoint; el Telegram Trigger HTTPS queda como alternativa futura con autorizacion explicita. El flujo completo en vivo con `TELEGRAM_BOT_TOKEN`, `n8n`, `PostgreSQL` y Google Sheets sandbox ya fue verificado con una cuenta real de Telegram (`evidencias/tg01-poller-check.md`, `evidencias/tg02-e2e-sheets.md`), quedando pendiente únicamente la prueba en vivo con una segunda cuenta real.
