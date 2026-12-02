# PymePilot AI: arquitectura y plan

## 1. Decisiones de arquitectura

| Decision | Eleccion | Motivo y limite |
|---|---|---|
| Dominio | Distribuidora colombiana de bicicletas, repuestos y accesorios | Es el caso indicado por el proyecto. No se afirma validacion por una pyme real. |
| Catalogo inicial | Bundle `demodb-research-snapshot/v2` de AdventureWorks OLTP, con manifiesto y checksums fijados | ZIP `adventureworks.zip` de 92,613,359 bytes, SHA-256 `4500e5223c3784f3bee90b69a085e746a48d46373d77c931fb1f0ee52b30f800`, ensamblado desde cinco partes. Se fijan por separado el commit Microsoft `beaab06ef72831089ca80e5355d65e661fd19b26` y el commit del conversor DemoDB `7b718b80513e9f9afa158d4f69183f73b3ed4c8b`; DemoDB es una conversion, no el artefacto original de Microsoft. |
| Fuente comercial | Google Sheets | Es la fuente de verdad para productos, ofertas, inventario, clientes, cotizaciones y pedidos. No se replica como base empresarial en PostgreSQL. |
| Estado tecnico | PostgreSQL interno en Compose | Guarda updates procesados, propuestas pendientes, claves idempotentes, cursores, leases y operaciones inciertas. No es fuente de verdad para registros comerciales confirmados. |
| Orquestacion | n8n `2.47.3`, release oficial e imagen fijada por digest | Los agentes, memoria, herramientas, contratos, validaciones y persistencia comercial viven en n8n. Las credenciales se crean fuera de los JSON exportados. |
| Interfaz de clientes | Telegram Bot API | El actor se deriva de un update autenticado; el cliente no envia su propio rol o identificador de propietario. |
| Interfaz de administracion | Streamlit como cliente delgado | Llama a n8n por `http://n8n:5678`; no accede a Sheets ni PostgreSQL directamente. |
| Administracion inicial | Usuarios internos por rol (`admin`, `operator`, `viewer`) en almacén local `0o600` + `.env` | Limite explicito del MVP universitario (una sola empresa). `admin` controla usuarios, pedidos, costos y rentabilidad; el backend n8n mantiene la autoridad final sobre escrituras. |
| Modelo | `nvidia/nemotron-3.5-super-vl:free` via OpenRouter, temperatura `0` | El catalogo publico lo lista con `tools`, `tool_choice`, `temperature`, `response_format` y `structured_outputs`; verificado en vivo con credencial local en `evidencias/live-integration-2026-11-28.md` y `evidencias/tg02-e2e-sheets.md`. |
| Moneda y costos | Cada importe lleva codigo de moneda y fuente; costos de compra no se deducen de `StandardCost` | `ProductVendor` y compras no identifican moneda por fila. Filas historicas se etiquetan historicas y no vigentes; ofertas de demostracion se etiquetan sinteticas. |

## 2. Topologia

```mermaid
flowchart LR
  Telegram[Telegram Bot API] -->|getUpdates, HTTPS saliente| Poller[Poller privado saliente]
  Poller -->|POST interno autenticado| CustomerIngress[n8n: ingreso de cliente]
  Browser[Administrador en navegador] -->|Puerto privado| Streamlit[Streamlit CRM]
  Streamlit -->|HTTP interno n8n:5678, contrato v1| AdminIngress[n8n: webhooks administrativos]
  CustomerIngress --> Agent[Agente comercial publico]
  AdminIngress --> AdminAgent[Agente administrativo]
  Agent --> SafeTools[Herramientas publicas allowlist]
  AdminAgent --> PrivateTools[Herramientas internas]
  SafeTools --> Sheets[(Google Sheets: verdad comercial)]
  PrivateTools --> Sheets
  CustomerIngress --> Tech[(PostgreSQL: estado tecnico)]
  AdminIngress --> Tech
  Writer[n8n: escritor serializado y reconciliador] --> Sheets
  Writer --> Tech
  Agent -->|Telegram credential| Telegram
```

En `docker-compose.yml`, `postgres` y `n8n` comparten la red interna `database` (`internal: true`), mientras `n8n`, `workspace`, `streamlit` (profile `app`) y `telegram-poller` (profile `telegram`) operan en la red `egress`. PostgreSQL no publica puertos. La comunicacion de Streamlit a n8n usa el DNS de Compose (`http://n8n:5678`). El editor n8n y Streamlit permanecen en loopback privado cuando se usa un override local (`127.0.0.1:5678` y `127.0.0.1:8501`) y no se publican endpoints administrativos.

Telegram Trigger de n8n instala un webhook HTTPS; ese camino no se usa por defecto porque no hay autorizacion para exponer puertos. Para el entorno privado, un poller de transporte (`scripts/telegram/poller.py`) usa long polling `getUpdates` saliente, mantiene el cursor tecnico y reenvia updates al webhook interno autenticado de n8n. El agente, permisos, deduplicacion, confirmaciones y escritura permanecen en n8n/PostgreSQL. El token vive en secreto runtime y nunca en URL literal versionada, JSON exportado o logs. La integracion con Telegram Bot API ya fue verificada en vivo con una cuenta real (`evidencias/tg01-poller-check.md`, `evidencias/tg02-e2e-sheets.md`), quedando pendiente únicamente la prueba manual en vivo con una segunda cuenta real (`AC-13`).

## 3. Responsabilidades y limites

### Streamlit

- Autentica usuarios internos configurados (`admin`, `operator`, `viewer`), conserva usuario/rol en la sesión y aplica proyección de módulos y campos sensibles según el rol.
- Presenta dashboard (resumen de catálogo/operación + cotizaciones/pedidos), navegador amigable de registros (sin exponer JSON crudo por defecto), estadísticas, gestión de usuarios (solo `admin`), asistente administrativo con historial y JSON saneado (`app/pages/assistant.py`), operaciones confirmadas en 2 pasos (`app/pages/operations.py`) y descargas PDF separadas por rol (`app/services/reports.py`).
- Envia contratos JSON versionados por HTTP interno a n8n.
- Toda escritura administrativa requiere vista previa y confirmacion del formulario. Sin la confirmacion local no se construye ni envia la solicitud; la gestión crítica de pedidos, costos y rentabilidad corresponde exclusivamente al Administrador.
- Genera PDFs con datos entregados por endpoints administrativos autenticados. No calcula rentabilidad ni lee Sheets.

### n8n

- Valida cada frontera y determina rol por canal autenticado y credencial, nunca por texto libre del LLM.
- Ejecuta el agente ReAct, llama herramientas con descripciones restrictivas, mantiene memoria por sesion y consulta fuentes verificables.
- Mantiene entradas separadas de cliente y administrador. El contexto de cliente no recibe filas privadas.
- Revalida todas las confirmaciones, transiciones y escrituras de manera determinista antes de llamar a Google Sheets.
- Escribe la verdad comercial en Sheets y registra operaciones tecnicas en PostgreSQL.

### PostgreSQL

Tablas y funciones técnicas (`n8n/postgres/001..004`):

- `telegram_updates(bot_id, update_id, status, attempts, received_at, finished_at, request_id, lease_until)` con clave unica `(bot_id, update_id)` para deduplicacion y recuperacion tras caida.
- `sessions(session_id PRIMARY KEY, channel, actor_key, created_at, closed_at)` para asociar contexto tecnico al canal y actor autenticado.
- `pending_proposals(proposal_id PRIMARY KEY, actor_key, chat_key, session_id, version, action, expires_at, state, source_hash, snapshot_json, token_hash, consumed_at)` para autorizaciones aun no comerciales.
- `admin_write_previews(preview_id PRIMARY KEY, admin_session, action, target_id, target_version, payload_hash, expires_at, state)` para ligar la confirmacion del CRM a los parametros exactos mostrados.
- `operations(operation_id PRIMARY KEY, idempotency_key UNIQUE, actor_key, action, target_id, payload_hash, expected_manifest_json, state, attempts, created_at, updated_at)` para reclamar y reconciliar escrituras. Las claves semanticas son una cotizacion por propuesta/version y un pedido por cotizacion.
- `writer_lease` para limitar a un escritor automatizado de Sheets a la vez.
- `trm_cache` (`003_trm_cache.sql`) y funciones PL/pgSQL (`002_write_intents.sql`, `003_trm_cache.sql`, `004_customer_registration.sql`: `reserve_admin_write`, `reserve_customer_write`, `claim_sheet_write`, `arm_sheet_write`, `finish_sheet_write`, `get_valid_trm_cache`, `upsert_trm_cache`, `reserve_customer_registration`) para caché TTL de TRM, registro idempotente `/start` y transiciones atómicas de intención/lease.

No almacenar alli cotizaciones, pedidos, proveedores ni inventario como autoridad paralela. Los mensajes privados no se escriben en logs. La memoria conversacional Window Buffer se limita a la sesion viva y a una ventana de contexto; reiniciar n8n puede vaciarla, limitacion documentada. El claim de un update distingue recibido, en proceso, completado e incierto; un lease vencido recupera el trabajo sin omitir la clave unica `(bot_id, update_id)`.

## 4. Datos, transformacion y moneda

### Procedencia

1. Fuente upstream: [Microsoft SQL Server samples - AdventureWorks](https://github.com/microsoft/sql-server-samples/tree/beaab06ef72831089ca80e5355d65e661fd19b26/samples/databases/adventure-works), commit `beaab06ef72831089ca80e5355d65e661fd19b26`, licencia MIT del repositorio de muestras.
2. Bundle elegido: [DemoDB research snapshot v2](https://demodb.dev/research-snapshots/adventureworks.manifest.json), manifiesto SHA-256 `c48b8386f63c6d935926921d28a2105da1f03805c16f32e13959a89bc1a23c4d`, cinco partes y ZIP reconstruido SHA-256 `4500e5223c3784f3bee90b69a085e746a48d46373d77c931fb1f0ee52b30f800`. DemoDB declara commit de conversion `7b718b80513e9f9afa158d4f69183f73b3ed4c8b`, datos MIT y metadata semantica CC0-1.0. La evidencia local guarda bytes, hashes y fecha observada; no se afirma que exista un release ID inmutable.
3. Conversor alternativo investigado, no elegido como fuente primaria: [AdventureWorks-for-Postgres](https://github.com/lorint/AdventureWorks-for-Postgres), un port comunitario con diferencias de vistas.

El ETL conserva IDs originales, hash y fecha de descarga, normaliza tipos, verifica claves e informa filas sin categoria/proveedor. Los CSV originales descargados no se versionan si el tamano lo hace impractico; se guarda el manifiesto y la descarga queda automatizada.

### Reglas de mapeo

- `Production.Product`, categorias, subcategorias e inventario propio alimentan el catalogo y las existencias internas. Inventario propio no equivale a inventario del proveedor.
- `Purchasing.ProductVendor` establece la relacion producto-proveedor y sus cantidades minimas/maximas de pedido; esos limites no se interpretan como disponibilidad.
- `PurchaseOrderDetail` se enlaza al proveedor mediante `PurchaseOrderHeader.VendorID`. Sus precios son historicos y no incluyen moneda por fila; no se presentan como oferta vigente ni se convierten sin moneda comprobada.
- `SalesOrderDetail` puede apoyar analisis historico, manteniendo su relacion con orden, fecha y moneda de la orden cuando sea aplicable.
- `Production.Product.StandardCost` no se usa como costo real de adquisicion.
- Productos sin relacion proveedor se excluyen del ranking real. Una oferta complementaria lleva `source=synthetic_demo`, `offer_status=active`, `availability_source=synthetic_demo`, moneda declarada (`COP`/`USD`), fecha de referencia y ventana `valid_from`..`valid_to` de demostracion. Ninguna vista la llama oferta actual.
- Una categoria, pais, garantia, contacto o condicion sin fuente no se inventa como dato original. Los complementos necesarios son sinteticos y quedan etiquetados.

### TRM

Endpoint consultado: `https://api.datos.gov.co/resource/32sa-8pi3.json`. La respuesta real observada contiene `valor`, `unidad`, `vigenciadesde` y `vigenciahasta`; ejemplo de `unidad`: `COP`. El prototipo convierte solo pares USD/COP verificados; una moneda desconocida bloquea la conversion. La fecha comercial se resuelve en `America/Bogota`, y los timestamps se persisten en UTC. La seleccion filtra la fecha de cotizacion dentro de la vigencia y no usa el primer registro sin ordenar. La cotizacion conserva valor, par, fechas, fuente y `trm_retrieved_at`. Cache con expiracion definida. Si la API falla y no existe una tasa valida para esa fecha, bloquear la conversion dependiente.

## 5. Dinero, optimizacion y ranking

- Usar `Decimal`, codigo ISO de moneda y regla `ROUND_HALF_UP` a peso entero para totales COP. No usar float en resultados monetarios.
- Conservar `source_currency` y `sale_currency` por linea; `costo_total` interno se normaliza a COP solo con una tasa verificada. Nunca usar una sola etiqueta de moneda para costo USD y precio de venta COP.
- `costo_total = costo_adquisicion_convertido + logistica + otros_costos_configurados`.
- `utilidad_estimada = precio_venta_sin_impuestos - costo_total`.
- `margen = utilidad_estimada / precio_venta_sin_impuestos`; si el precio es cero, no hay margen definido.
- `precio_minimo = costo_total / (1 - margen_minimo)` solo con `0 <= margen_minimo < 1`.
- `costo_maximo = presupuesto_sin_impuestos * (1 - margen_minimo)`.
- `descuento_maximo = 1 - precio_minimo / precio_lista` solo para lista positiva y monedas comparables.
- Los impuestos no se infieren de AdventureWorks ni de la TRM. El prototipo define si presenta valores antes de impuestos y explicita el tratamiento en la cotizacion.
- AdventureWorks no acredita precios, inventario o proveedores vigentes. La optimizacion solo usa ofertas activas dentro de vigencia. Si no hay evidencia suficiente devuelve `insufficient_data`.
- Primero filtrar restricciones obligatorias; despues calcular ranking multicriterio. Los pesos configurables deben sumar uno, y criterios ausentes redistribuyen peso solo segun una regla documentada.
- El resultado privado incluye justificacion, valores internos y evidencias. El resultado publico se construye con una allowlist independiente y no contiene costo, proveedor, margen, utilidad ni politica.

## 6. Contratos y transiciones

Schemas versionados en `contracts/v1/` separan `admin`, `customer`, `proposal`, `confirmation`, `supplier`, `order` y `evidence`. Campos monetarios se transportan como decimal en string mas `currency`; timestamps como UTC ISO 8601; IDs son opacos. Todas las respuestas conservan `output` y agregan `schemaVersion`, `requestId`, `status`, `data`, `evidence` y `requiresConfirmation` cuando aplique. La cotizacion conserva divisa de compra, divisa de venta, TRM y hora de recuperacion.

Entrada minima administrativa:

```json
{"sessionId":"admin-001","chatInput":"Compara ofertas vigentes para bicicletas de montana"}
```

`proposal_pending` existe solo como estado tecnico en PostgreSQL. El primer callback del cliente escribe una cotizacion con `status=accepted`; rechazo, caducidad y cambio de snapshot son `rejected`, `expired` y `superseded`. El segundo callback crea un pedido `confirmed` enlazado a la cotizacion aceptada. Los estados de pedido restantes son `preparing`, `awaiting_supply`, `ready_to_ship`, `shipped`, `delivered` y `cancelled`.

Transiciones permitidas de pedido:

```text
confirmed -> preparing | awaiting_supply | cancelled
preparing -> awaiting_supply | ready_to_ship | cancelled
awaiting_supply -> preparing | cancelled
ready_to_ship -> shipped | cancelled
shipped -> delivered
delivered -> (terminal)
cancelled -> (terminal)
```

Solo el endpoint administrativo puede cambiar estado. Cada cambio guarda estado anterior/nuevo, actor autenticado, fecha y operacion. El cliente puede leer estados permitidos, no mutarlos.

## 7. Confirmacion y consistencia entre stores

1. Crear propuesta pendiente con `proposalId`, version, actor autenticado, chat privado, `sessionId`, hash fuente, snapshot canonico (productos, cantidades, total, moneda, condiciones publicas y entrega), caducidad y token aleatorio cuyo hash se guarda en PostgreSQL.
2. Presentar el snapshot y botones distintos `Confirmar cotizacion` / `Rechazar`. La primera accion es `quote`; su token queda ligado a usuario, chat, sesion, propuesta, version, hash de snapshot y expiracion.
3. Reclamar la accion una sola vez con una transaccion PostgreSQL. Texto afirmativo libre, callback reenviado, accion equivocada o sesion cerrada no autoriza la escritura. `/nuevo` cierra la sesion e invalida propuestas pendientes ligadas a ella.
4. Releer Sheets antes de aceptar el snapshot. Si cambia precio, moneda, vigencia, disponibilidad o condicion, invalidar la propuesta; crear otra propuesta y solicitar nueva confirmacion. Nunca repricing silencioso.
5. Crear un manifiesto con IDs estables para `Quotes`, `QuoteDetails` y `Audit`; ejecutar sus `AppendCellsRequest` en una sola solicitud `spreadsheets.batchUpdate` de Google Sheets, con el mismo `operation_id` en las filas. Google documenta atomicidad de las solicitudes dentro de ese batch; esto no incluye la transaccion PostgreSQL.
6. Declarar exito solo ante respuesta HTTP exitosa con las respuestas esperadas de la API. Ante timeout/caida, releer cada tab por los IDs del manifiesto: si todas las filas esperadas existen una vez, reconciliar exito; si no aparece ninguna, mantener `uncertain` y pedir conciliacion antes de reintentar; si hay conjunto incompleto, duplicado o ambiguo, poner en cuarentena. No emitir un segundo append a ciegas.
7. Despues de persistir la cotizacion aceptada, enviar boton separado `Confirmar pedido`. Esa accion es `order` y usa una clave semantica `order:{quote_id}`. Al callback, releer disponibilidad y validar que el snapshot aceptado sigue vigente. Si no, detener y pedir nueva cotizacion y aprobaciones; si si, escribir `Orders`, `OrderDetails`, `OrderStatusHistory` y `Audit` en otro batch atomico de Sheets.
8. La cotizacion aceptada no reserva inventario. El mensaje y el documento lo indican; la disponibilidad vuelve a validarse al confirmar el pedido.

La cola serializada incluye todas las escrituras automatizadas. La batch request puede ser atomica dentro de Sheets y PostgreSQL puede hacer commit de sus propias tablas, pero no hay transaccion distribuida. Las ediciones manuales/otros integradores pueden romper invariantes y requieren conciliacion.

## 8. Workflows n8n

`n8n/workflow.json` es el workflow principal exportado. Flujos adicionales viven en `n8n/workflows/` y el README especifica orden de importacion, activacion, credenciales y configuracion. Usar nodos reales disponibles en n8n `2.47.3`; verificar importacion sin IDs de credencial ni datos privados embebidos.

1. **Admin chat:** Webhook POST versionado, autenticacion, validacion, agente con OpenRouter `temperature: 0`, Window Buffer Memory con clave de sesion y herramientas administrativas.
2. **Poller Telegram privado:** sidecar Python sin puerto entrante; hace long polling saliente con `getUpdates(timeout=25, limit=100, allowed_updates=[message, callback_query])`, usando una sola instancia. Lee el cursor tecnico, reenvia cada update al webhook interno autenticado de n8n y solo solicita el siguiente offset tras una respuesta de aceptacion durable. Redacta el token que forma parte del path HTTP en cualquier evento de diagnostico.
3. **Customer ingress:** Webhook interno de n8n autenticado para el poller, deduplicar `(bot_id, update_id)`, aceptar solo chats privados, resolver actor y sesion, agente cliente con herramientas sanitizadas y handler de callback separado. Reclamar update, proposal y efectos comerciales con claves semanticas unicas.
4. **Motor comercial:** lectura Sheets, normalizacion, herramienta JavaScript determinista, TRM, restricciones y alternativas. No entrega filas privadas al LLM publico.
5. **CRM API:** consultas paginadas (`/webhook/v1/admin/read`), previews/commits administrativos (`/webhook/v1/admin/write`), cambios de proveedor/oferta, estados de pedido, dashboard, grounding y datos de documento; `n8n` valida el token de servicio (`X-Pyme-Token`), sesión y hash de preview en PostgreSQL, mientras la autorización multiusuario por rol (`admin`, `operator`, `viewer`) opera en Streamlit (con propagación firmada hacia `n8n` en el roadmap post-MVP de `docs/LIMITACIONES.md`).
6. **Writer:** unica ruta de escritura a Sheets, clave idempotente, serializacion, batch por operacion, manifiesto, auditoria y reconciliacion.
7. **Notificaciones:** Telegram Bot API responde en el chat privado vinculado al update o consulta del cliente.

Las credenciales de OpenRouter, Telegram, Google y PostgreSQL se asignan fuera de los JSON exportados. El token Bot API se monta como secreto runtime del poller y como credencial n8n para responder al cliente. Antes de usar polling, comprobar `getWebhookInfo`; cambiar un bot que ya tiene webhook requiere una decision consciente y `deleteWebhook` sin descartar updates. Los workflows importados comienzan con `active: false` en Git; en el entorno local se importan y publican manualmente tras vincular credenciales.

## 9. Seguridad y privacidad

- No confiar en `actor_role`, `customer_id`, `telegram_user_id` o `chat_id` aportados por texto del usuario, LLM o body HTTP sin autenticacion.
- Ingreso Telegram privado: aceptar updates solo desde el poller autenticado; validar tipo, bot/chat privado, actor y callback, y deduplicar `(bot_id, update_id)`. Si se habilita un webhook publico en otro entorno, exigir `X-Telegram-Bot-Api-Secret-Token` y autorizacion explicita de exposicion.
- Canal Streamlit: credencial admin de interfaz mas una credencial de servicio distinta para webhooks admin; n8n vuelve a validar cada operacion. La confirmacion envia `preview_id`, ligado server-side a admin session, accion, target/version y hash de parametros; n8n verifica el hash antes de escribir. Mantener n8n editor privado y protegido por usuario de n8n.
- Separacion en consultas y respuesta final por allowlists explicitas. Filtrar el propietario en la lectura, proyectar datos publicos antes de enviarlos al LLM y volver a proyectar antes de llamar a Telegram. Nunca enviar costos/margen al contexto publico.
- No enviar al LLM IDs de Telegram, chat IDs, hashes de confirmacion ni datos de contacto no necesarios. No pedir direccion, email, telefono o documento para producir una propuesta.
- Confirmaciones verificadas en backend y consumidas una sola vez; el formulario UI por si solo no autoriza escritura.
- Limitar tamano de campos, numeros, fechas y codigos en limites HTTP. Escapar Markdown de salida, no habilitar HTML libre del modelo.
- El workflow Telegram no conserva payload de ejecucion exitoso/error con identidad del update; guarda estado tecnico minimo con `bot_id`, `update_id` y `request_id`. Los workflows administrativos conservan ejecuciones de n8n solo para operadores autorizados, con retencion/pruning de siete dias y sin secretos. La audit sheet guarda metadatos saneados.
- No registrar prompts, tokens, credenciales, callbacks ni PII completa. Registrar IDs tecnicos y resultados necesarios para auditoria.
- No incluir clientes reales ni secrets en fixtures. `.env.example` contiene nombres y valores inocuos.

## 10. Interfaz, informes y presentacion

Streamlit implementa dashboard, proveedores/ofertas, cotizaciones, pedidos, estadisticas y asistente administrativo. Todo valor viene de contrato n8n. Los datos sintéticos tienen etiqueta visible. En asistentes administrativos se muestra estado de ejecucion, evidencia y JSON crudo saneado.

Escrituras admin muestran los parametros antes de confirmar; un formulario sin confirmacion no realiza ninguna llamada. La cotizacion PDF contiene solo informacion publica. El informe de rentabilidad se descarga por una ruta admin y contiene fuente, moneda, TRM, costos y supuestos.

La presentacion tiene diez diapositivas maximo y fuente versionada en `presentacion/`. La guia de demostracion reserva diez minutos para memoria, sesiones independientes, grounding, escritura rechazada/aprobada, alternativas, estado de pedido y PDFs.

## 11. Estrategia de verificacion

| Capa | Pruebas | Evidencia |
|---|---|---|
| Unitarias | Decimal, TRM, restricciones, ranking, schemas, transiciones y proyecciones publicas/privadas | Salida pytest y cobertura de contratos |
| Datos/ETL | checksums, esquema, IDs, llaves foraneas, productos filtrados, relaciones vendor-product y filas sin proveedor | Reporte JSON/CSV con contadores y errores |
| NLP offline | 50 casos fijados, expected intent/entities/cantidad/presupuesto, confusion y F1 | reporte de metricas con conjunto y evaluador versionados |
| Seguridad | actor manipulado, prompt injection, campo privado, pedido de terceros, confirmacion cruzada, expirada, replay y duplicado | casos de pruebas con resultados por escenario |
| Workflow | JSON valida; n8n 2.47.3 importa; contrato prod responde; ejecuciones muestran grounding | JSON, salida CLI/UI n8n y ejecuciones redacted |
| Integracion | Postgres real, servicio a servicio Compose, Google Sheets sandbox, OpenRouter y Telegram real | resultados separados por servicio y credencial |
| E2E/UI | navegador desktop y movil, estados vacio/error/cargando, PDF real y flujo Telegram | capturas recientes y registro de cada escenario |

Los objetivos de la guia (por ejemplo, F1 >= 90 %, finanzas y controles de seguridad al 100 %) se tratan como metas. Una prueba con fixtures no demuestra persistencia en Google, Telegram real ni LLM real.

## 12. Riesgos, limitaciones y bloqueos actuales

| Riesgo/bloqueo | Tratamiento |
|---|---|
| Docker, Compose y PostgreSQL verificados en host | 5 servicios activos (`postgres` `17.7-alpine` y `n8n` `2.47.3` `healthy`, `streamlit`, `telegram-poller`, `workspace`), `test_technical_state.py` `6 passed` en PostgreSQL vivo y conectividad interna verificada (`evidencias/qa-final.md`). En Codespaces mantener puertos `5678` y `8501` en `Private`. |
| Código completo implementado; capturas post-rediseño pendientes | `app/`, `scripts/`, `n8n/`, `presentacion/` y `tests/` pasan `make ci` (`ruff`, `basedpyright`, `161 passed` en sandbox, `validate_sdd.py`, `validate_traceability.py`) y `validate_workflows.py --version 2.47.3`; faltan capturas de navegador de `CRM-01` post-rediseño por ausencia de Chromium/Playwright en host. |
| Pendientes externos y manuales vigentes | Credenciales locales ya probadas en vivo contra OpenRouter, Google Sheets sandbox y Telegram Bot API (`evidencias/live-integration-2026-11-28.md`, `evidencias/tg02-e2e-sheets.md`); permanecen pendientes la 2da cuenta real de Telegram (`AC-13`), `DAT-03 --apply` externo con autorización explícita, el ensayo cronometrado de la demo `<= 10 min` (`AC-37`) y las mejoras post-MVP listadas en `docs/LIMITACIONES.md`. |
| Telegram exige webhook HTTPS accesible para Trigger | No abrir puerto publico sin autorizacion. El MVP opera con polling privado saliente (`scripts/telegram/poller.py`, perfil `telegram`) y deja el webhook HTTPS para el roadmap post-MVP. |
| AdventureWorks no es inventario de una distribuidora | Subset historico importado con licencia/procedencia (`260` productos, `104` proveedores, `188` inventario); no se presentan precios historicos como vigentes. Ofertas `synthetic_demo` separadas. |
| Google Sheets no ofrece transaccion distribuida | Un escritor (`sheets-writer.json`), IDs idempotentes, reconciliacion y documentacion; no prometer exactly-once ni impedir ediciones manuales. |
| Memoria Window Buffer esta en proceso | Funciona dentro de sesion activa (`k=10`); puede perderse al reiniciar n8n. No usarla como auditoria o autoridad empresarial. |
| TRM no disponible para fecha consultada | Bloquear conversion que depende de TRM en vez de reutilizar una tasa sin vigencia (`TrmService` fail-closed y `003_trm_cache.sql`). |

## 13. Versiones y reproducibilidad

- n8n `2.47.3`; Docker Hub manifest index `sha256:6723b440354bb8e1395a1ecee12685fe03923f897bf6e4d5bb2c6c2bd2051697`.
- PostgreSQL `17.7-alpine`; manifest index `sha256:bb377b7239d2774ac8cc76f481596ce96c5a6b5e9d141f6d0a0ee371a6e7c0f2`.
- Streamlit `1.67.0`, fpdf2 `2.9.0` y httpx2 `2.16.2` fijados en `pyproject.toml` y `uv.lock` (exportados a `app/requirements.txt`).
- `.python-version` fija Python `3.14` (ejecutado con Python `3.14.10` en `.venv` local y `python:3.14.2-slim-bookworm` en `Dockerfile`). La sincronización con `uv 0.13.10`, exportación y suite completa ya están verificadas (`make ci`).
- Modelo `nvidia/nemotron-3.5-super-vl:free` verificado tanto en `/api/v1/models` como en llamadas reales con `temperature: 0` y tool calling (`evidencias/live-integration-2026-11-28.md`, `evidencias/tg02-e2e-sheets.md`).
- Las imagenes Compose se fijan por digest de manifest index para reproducibilidad multi-arquitectura.
- `.env.example` nunca tiene tokens reales. Compose separa secretos del workflow exportado.

## 14. Fuentes consultadas

- Clase 10: https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/tree/main/Clase%2010
- Clase 11: https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/tree/main/Clase%2011
- n8n webhook production/test y ejecuciones: https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/
- OpenRouter API y tool calling: https://openrouter.ai/docs/api-reference/overview
- Google Sheets values API: https://developers.google.com/workspace/sheets/api/guides/values
- Telegram Bot API: https://core.telegram.org/bots/api
- TRM Socrata: https://www.datos.gov.co/resource/32sa-8pi3.json
- AdventureWorks upstream y procedencia: https://github.com/microsoft/sql-server-samples/tree/master/samples/databases/adventure-works
- AdventureWorks exportado y checksums: https://adventureworks.demodb.dev/downloads/
- Postgres n8n node y parametros: https://docs.n8n.io/integrations/builtin/app-nodes/n8n-nodes-base.postgres/
- Streamlit `st.plotly_chart`: https://docs.streamlit.io/develop/api-reference/charts/st.plotly_chart
- fpdf2 Unicode y fuentes: https://py-pdf.github.io/fpdf2/Unicode.html
- Layout `fixed-sidenav-shell`: https://github.com/changeroa/StyleGallery/blob/main/patterns/viewport-shell/fixed-sidenav-shell.md
