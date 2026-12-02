# Contexto academico y decisiones de transferencia

## Fuentes consultadas

Consulta directa de materiales oficiales del repositorio del curso en la rama `main`, el 26 de noviembre de 2026. No se consulto, descargo ni copio el directorio `solucion-referencia/`.

| Material | URL | Conceptos verificados |
|---|---|---|
| Clase 10, `Presentacion.tex` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2010/Presentacion.tex | Arquitectura dirigida por eventos, payload JSON, ReAct (Thought/Action/Observation), separacion modelo/agente, temperatura cero, memoria de ventana, grounding, descripcion de herramientas, webhook test/produccion y pestaña Executions. |
| Clase 10, `Guia_Codespace.md` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2010/Guia_Codespace.md | n8n self-hosted con Docker, importacion de workflow, credencial OpenRouter manual, Google Sheets, contrato HTTP, activacion y diagnostico de URL de prueba frente a produccion. |
| Clase 10, workflow JSON | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2010/Clase10%20-%20Agente%20Logistica%20UNAL.json | Webhook, AI Agent, OpenRouter Chat Model a temperatura cero, Window Buffer Memory con ventana 10 y herramientas Google Sheets/HTTP Request con descripciones. |
| Clase 10, `Peticion.py` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2010/Peticion.py | Cliente de ejemplo con `sessionId`, `chatInput`, prioridad de URL y respuestas con `output`. Es material de referencia conceptual, no codigo copiado al producto. |
| Clase 10, `.env.example` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2010/.env.example | Credenciales se configuran en n8n; el ejemplo no versiona una API key real. |
| Clase 11, `Presentacion.tex` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2011/Presentacion.tex | Spec-Driven Development, `SPEC.md` como fuente de requisitos, tareas con evidencia, skills, thin client, confirmacion de escritura, memoria, panel de grounding y generacion de archivos. |
| Clase 11, `SPEC.md` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2011/SPEC.md | Historias, contratos de chat/ingesta, criterios verificables, limites de PDF y doble control de escritura. |
| Clase 11, `PLAN.md` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2011/PLAN.md | Streamlit y n8n en Compose, DNS interno `http://n8n:5678`, responsabilidades del cliente delgado y decisiones de arquitectura. |
| Clase 11, `TASKS.md` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2011/TASKS.md | Descomposicion en tareas con pruebas y evidencia por incremento. |
| Clase 11, `AGENTS.md` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2011/AGENTS.md | Reglas del repositorio, proteccion de secretos y verificacion antes de cerrar tareas. |
| Clase 11, `pasos.md` | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2011/pasos.md | Secuencia operativa de Codespaces, n8n publicado, cliente Streamlit y verificacion manual. Las referencias antiguas a comandos se consideran contexto de esa clase, no configuracion de este proyecto. |
| Clase 11, workflow JSON | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/blob/main/Clase%2011/Clase11%20-%20Agente%20Logistica%20UNAL.json | Webhook de agente y rama separada de ingesta PDF; estructura n8n inspeccionada para aprender contratos, no copiada como solucion empresarial. |
| Clase 11, `starter/app.py` y requirements | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/tree/main/Clase%2011/starter | Esqueleto de estudiante con puntos de extension para chat, grounding, confirmacion y PDF. |
| Clase 11, skills de estudiante | https://github.com/UN-GCPDS/ProcesamientoLenguajeNatural/tree/main/Clase%2011/skills | Contratos y procedimientos reutilizables especificos del starter. |

Los materiales de Clase 10 y 11 tienen contextos distintos y muestran configuraciones de versiones diferentes. Para este proyecto se prioriza la arquitectura de Clase 11 y el requisito del proyecto final: Streamlit y n8n en el mismo Compose, comunicacion por DNS del servicio y Streamlit como cliente delgado. No se usa un endpoint publico de Codespaces para llamadas internas.

## Conceptos aplicados a PymePilot

- **ReAct:** el agente clasifica, elige herramienta, observa datos verificables y redacta una respuesta. El modelo no calcula precios ni escribe libremente.
- **Temperatura cero:** cada modelo asociado a un agente se configura a `0` para hacer mas estables la seleccion de herramientas y la extraccion estructurada.
- **Window Buffer Memory:** clave vinculada a una sesion estable y ventana limitada. La memoria no autentica al actor ni reemplaza Sheets/PostgreSQL. La memoria en proceso puede reiniciarse al reiniciar n8n.
- **Grounding:** productos, ofertas, inventario, cotizaciones y estados se consultan desde herramientas controladas conectadas a Google Sheets. Cada respuesta incluye referencias y fecha cuando el contrato lo permite.
- **Herramientas restrictivas:** las descripciones de herramienta nombran la intencion, argumentos y prohibiciones. Las reglas criticas se vuelven a validar en workflow Code/Postgres antes de escribir.
- **HTTP estable:** `sessionId` y `chatInput` sostienen compatibilidad con el ejercicio de Clase 10; la respuesta conserva `output` y agrega campos versionados.
- **Webhook de prueba/produccion:** `/webhook-test/` requiere escucha de prueba. `/webhook/` requiere workflow publicado/activo. El editor y los endpoints administrativos no se abren publicamente.
- **Observabilidad:** usar pestaña Executions de n8n para operaciones reales y guardar evidencia saneada con `requestId`/`operation_id`, nunca secretos o conversacion privada completa.
- **SDD:** SPEC define que debe ocurrir, PLAN las decisiones, TASKS los cambios y evidencias, AGENTS las reglas, skills los procedimientos locales y la matriz traza criterios de aceptacion.
- **Cliente delgado:** Streamlit presenta datos devueltos por n8n, conserva historial de interfaz y recoge aprobaciones. n8n mantiene permisos, grounding, reglas de negocio y persistencia.
- **Confirmacion:** una casilla visual no es la autoridad. La escritura se permite solo con identidad, operacion, entidad, version y vigencia verificadas en backend.
- **Documentos:** los datos para la cotizacion publica y el informe privado proceden de rutas/allowlists distintas; no son dos vistas del mismo payload.

## Adaptacion y conceptos no copiados

PymePilot no es el agente logistico del laboratorio. Su dominio es el comercio de bicicletas. Sus capacidades propias son optimizacion de una canasta, restricciones de presupuesto/margen/fecha, ranking de proveedores, TRM, gestion de cotizacion/pedido y aislamiento entre canal cliente y canal administrador. Los workflows de clase incluyen IDs de credenciales y referencias a hojas de otra actividad; no se han trasladado a los workflows del proyecto.

## Fuentes tecnicas adicionales verificadas

- n8n `2.47.3` aparece como release oficial publicada el 9 de noviembre de 2026: https://github.com/n8n-io/n8n/releases/tag/n8n%402.47.3.
- Documentacion n8n diferencia URLs de prueba y produccion y exige publicar el workflow para que responda el webhook de produccion: https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/.
- OpenRouter documenta `temperature`, `tools`, `tool_choice` y `response_format` en su API: https://openrouter.ai/docs/api-reference/overview.
- Google Sheets API documenta `spreadsheets.batchUpdate` como batch atomico dentro de Sheets y `spreadsheets.values.batchUpdate` como recurso de valores distinto. Ninguno comparte transaccion con PostgreSQL: https://developers.google.com/workspace/sheets/api/guides/batchupdate y https://developers.google.com/workspace/sheets/api/guides/values.
- Telegram Bot API requiere HTTPS para requests y tiene callbacks de inline keyboard: https://core.telegram.org/bots/api.
- La Bot API ofrece long polling con `getUpdates`; este método no funciona mientras haya webhook activo y el offset mayor que `update_id` confirma el update. Para el modo privado se implementa un poller de transporte separado (`scripts/telegram/poller.py`) que reenvía updates a n8n por la red interna (`/webhook/v1/internal/telegram/update`), no un Telegram Trigger expuesto públicamente: https://core.telegram.org/bots/api/methods/getupdates y https://docs.n8n.io/integrations/builtin/trigger-nodes/n8n-nodes-base.telegramtrigger/.
- `getUpdates` hace long polling, no funciona mientras haya un webhook saliente y confirma updates con un `offset` mayor que `update_id`; la API recomienda recalcular el offset tras cada respuesta: https://core.telegram.org/bots/api/methods/getupdates. `deleteWebhook` permite volver a polling y ofrece `drop_pending_updates`: https://core.telegram.org/bots/api/methods/deletewebhook.
- n8n Telegram Trigger configura un webhook; no es un nodo de polling. Para el demo privado se elige un sidecar de transporte con `getUpdates` que reenvía cada update al webhook interno de n8n. El token Bot API forma parte de la URL y debe permanecer en secreto runtime y fuera de logs/workflows exportados.
- OpenRouter `/api/v1/models` consultado sin credencial: `nvidia/nemotron-3.5-super-vl:free` aparece con `tools`, `tool_choice`, `temperature`, `response_format` y `structured_outputs`. Solo se comprobo el catalogo; no se hizo inferencia: `evidencias/openrouter-model-check.md`.
- TRM Socrata consultada directamente. La respuesta del 26 de noviembre de 2026 incluye `valor`, `unidad`, `vigenciadesde` y `vigenciahasta`; no se selecciona registro solo por posicion.
- Procedencia AdventureWorks: https://github.com/microsoft/sql-server-samples/tree/master/samples/databases/adventure-works y exportacion derivada con snapshot/checksums en https://adventureworks.demodb.dev/downloads/.

## Bloqueos de demostracion

En la fase inicial del proyecto (26 de noviembre de 2026), Docker/Compose y las credenciales de OpenRouter, Google Sheets y Telegram no estaban presentes. Actualmente el stack Docker Compose, PostgreSQL, los 4 workflows n8n, la lectura/escritura controlada en Google Sheets sandbox, OpenRouter `T=0` y el polling privado de Telegram (`scripts/telegram/poller.py`) ya se encuentran verificados localmente y con una cuenta real de prueba. El `Telegram Trigger` por webhook sigue sin utilizarse porque requiere HTTPS público, y los pendientes vigentes (capturas navegador `CRM-01` post-rediseño, segunda cuenta Telegram real, demo cronometrada `<= 10 min` y `DAT-03 --apply` externo) se documentan en `docs/LIMITACIONES.md`.
