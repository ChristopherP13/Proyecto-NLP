# Revision independiente de arquitectura

Fecha: 2026-11-26. Revisor read-only: Oracle. No se ejecuto codigo, no se usaron credenciales ni se consulto `solucion-referencia/`.

## Veredicto recibido

Oracle recomienda bloquear la aprobacion del SDD hasta especificar las confirmaciones comerciales y la recuperacion de escrituras inciertas, y elegir el ingreso privado de Telegram. Se conserva la frontera Google Sheets como verdad comercial y PostgreSQL solo como estado tecnico.

## Hallazgos y respuesta documental

| ID | Hallazgo | Cambio documental | Estado |
|---|---|---|---|
| O-01 | La autorizacion para cotizacion y pedido debe ser distinta y ligada al snapshot exacto. | `SPEC.md` define callback `quote` y callback `order`; `PLAN.md` liga token a actor/chat/sesion/accion/version/hash/expiracion; `TASKS.md` y la matriz prueban accion incorrecta, payload alterado y replay. | Actualizado; pruebas de implementacion pendientes |
| O-02 | Cabecera, detalles e historial deben constituir una operacion reconciliable. | `PLAN.md` y `docs/DICCIONARIO_DATOS.md` especifican `operation_id`, manifiesto y un `spreadsheets.batchUpdate`; ante outcome incierto no se repite append a ciegas. | Actualizado; Google sandbox pendiente |
| O-03 | Deduplicacion y rotacion `/nuevo` deben ser atomicas por actor. | Clave tecnica `(bot_id, update_id)`, estado/lease, cierre de sesion e invalidacion de propuestas pendientes al crear sesion nueva. | Actualizado; runtime pendiente |
| O-04 | Ownership se controla en lectura/prompt/respuesta y los previews admin deben quedar ligados a parametros. | Proyeccion publica antes y despues del LLM; `admin_write_previews` liga admin session, target/version y hash. Se especifica retencion separada de ejecuciones Telegram/admin. | Actualizado; validacion de implementacion pendiente |
| O-05 | Divisa de compra/venta, estado de oferta y TRM necesitan procedencia explicita. | Diccionario separa `source_currency` y `sale_currency`, agrega `offer_status`, `trm_pair`, vigencia, recuperacion y fecha comercial colombiana. | Actualizado; ETL/TRM code pendiente |
| O-06 | Webhook Telegram publico contradice la restriccion de no abrir puertos. | Se documenta polling privado como alternativa autorizable y se deja Trigger HTTPS solo como opcion que requiere autorizacion. | Pendiente de incorporar verificacion de documentacion oficial de polling y cerrar topology |

## Pruebas y limites

Esta revision critica documentos, no demuestra runtime, permisos ni persistencia. No se han ejecutado pruebas de Postgres, n8n, Google Sheets, OpenRouter, Telegram, Streamlit o PDFs. El SDD permanece sin sign-off hasta cerrar O-06, terminar la revision de Momus y sincronizar las tareas/matriz con las decisiones finales.
