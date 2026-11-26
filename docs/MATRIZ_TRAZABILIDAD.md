# Matriz de trazabilidad de PymePilot AI

Estados: `Investigado` significa que se consultó una fuente, no que exista una implementación. `Pendiente` significa que aún falta evidencia ejecutada. `Bloqueado` requiere el recurso nombrado. Ningún mock acredita integración externa.

| ID | Requisito / aceptación | Archivo o componente responsable | Prueba principal | Evidencia | Estado inicial |
|---|---|---|---|---|---|
| AC-01 | Streamlit y n8n en Compose, llamada por DNS interno | `docker-compose.yml`, `app/services/n8n_client.py` | Integración HTTP Streamlit -> `http://n8n:5678` | `evidencias/compose-http.md` | Pendiente, Docker ausente |
| AC-02 | Webhook n8n producción y contrato versionado | `n8n/workflow.json`, `contracts/v1/` | Importar en n8n `2.47.3`, POST producción y validar schema | `evidencias/n8n-production.md` | Bloqueado por runtime |
| AC-03 | Contrato base `sessionId`, `chatInput`, respuesta `output` | `contracts/v1/admin-chat.*` | Casos request/response válidos e inválidos | `tests/unit/test_contracts.py` | Pendiente |
| AC-04 | LLM a temperatura cero y tool calling | Workflow de agentes | Inspección de nodo y ejecución del agente | `evidencias/openrouter-agent.md` | Bloqueado por credencial |
| AC-05 | Memoria estable e independiente por sesión | Memoria n8n y `sessionId` | Dos turnos misma sesión y sesión distinta aislada | `tests/integration/`, evidencia n8n | Pendiente, ejecución real bloqueada |
| AC-06 | Grounding desde fuente de verdad Sheets | Herramientas de lectura n8n | Cambiar una fila de test y observar respuesta/evidencia | `evidencias/sheets-grounding.md` | Bloqueado por Google |
| AC-07 | Tool descriptions restrictivas | Herramientas del agente en workflow | Tool recibe intención/args y no accede a acción fuera de alcance | `tests/security/` | Pendiente |
| AC-08 | Panel administrativo con JSON crudo de grounding | `app/pages/`, contrato de evidencia | Respuesta real, sanitizada y correlacionada | `evidencias/grounding-ui/` | Pendiente |
| AC-09 | Ninguna escritura de Streamlit sin checkbox/confirmación | Formularios CRM | Probar submit desmarcado y observar cero solicitudes | `evidencias/admin-write-guard.md` | Pendiente |
| AC-10 | Validación programática en backend | Webhooks de escritura n8n | Rechazo de rol, versión, vigencia, actor o estado inválido | `tests/security/` | Pendiente |
| AC-11 | Confirmación cliente específica, por acción, sobre snapshot de propuesta | Telegram callback + PostgreSQL | Rechazar actor/chat/sesión/acción/version/hash/expiración/replay cruzados | `evidencias/confirmation-tests.json` | Pendiente, runtime/Telegram bloqueados |
| AC-12 | Dedupe `(bot_id, update_id)`, polling privado y aislamiento de sesión | Poller privado + `n8n/workflows/telegram-customer.json` | Repetición, reanudación tras crash, `/nuevo` y actor distinto | `evidencias/telegram-isolation.md` | Pendiente, requiere token/runtime |
| AC-13 | El cliente solo ve sus propias cotizaciones/pedidos | Tool de lectura pública | Pedir ID ajeno y comprobar denegación sin datos filtrados | `tests/security/` | Pendiente |
| AC-14 | Campos privados ausentes del contexto público | Allowlist pública y sanitizador | Prompt injection solicita costo, margen o proveedor | `tests/security/` | Pendiente |
| AC-15 | Consultar y modificar proveedores con confirmación | CRM + writer n8n | Alta/edición/desactivación en Sheet sandbox | `evidencias/supplier-crud.md` | Bloqueado por Google |
| AC-16 | Máquina de estados coherente y auditable | Workflow CRM de pedidos | Tabla de transiciones válidas e inválidas | `tests/unit/test_order_state.py` | Pendiente |
| AC-17 | Dashboard distingue cotizado, confirmado y entregado | Dashboard Streamlit | Totales contrastados con filas de fixture y luego Sheet real | `tests/unit/`, captura | Pendiente |
| AC-18 | Estadísticas con fuente y periodo definidos | `app/pages/estadisticas.py` | Agregados frente a dataset conocido y filtros de fecha | `tests/unit/` | Pendiente |
| AC-19 | PDF comercial sin costos/proveedor/margen | Generador de cotización | Inspeccionar campos y texto extraído del PDF | `evidencias/pdf-publico/` | Pendiente |
| AC-20 | PDF interno con costo, TRM, utilidad, margen y justificación | Generador de informe interno | Fixture de rentabilidad y render de cada página | `evidencias/pdf-interno/` | Pendiente |
| AC-21 | Chat Streamlit conserva historial y sesión | `app/pages/asistente.py` | Dos turnos en la misma sesión, cambio de sesión y reentrada | `evidencias/admin-memory/` | Pendiente |
| AC-22 | Estado vacío, cargando y error en español | Páginas Streamlit y cliente n8n | Render de respuesta vacía, held y error | Capturas por estado | Pendiente |
| AC-23 | No guardar credenciales en Git/workflows/fixtures/logs | `.gitignore`, configuración, sanitizadores | Escaneo de secretos del repositorio | `evidencias/secrets-scan.txt` | Pendiente |
| AC-24 | TRM elegida por fecha y vigencia; valor persiste en cotización | Herramienta TRM n8n | Fixture de fechas y respuesta real Socrata | `evidencias/trm-tests.json` | Esquema investigado; prueba de código pendiente |
| AC-25 | Conversión se bloquea sin TRM válida | Motor comercial | Fecha sin tasa y fallo de API | `tests/unit/`, `tests/integration/` | Pendiente |
| AC-26 | Cálculos Decimal: utilidad, margen, mínimo, costo máximo, descuento | `app/services/commercial.py`, n8n Code | Límites matemáticos y moneda | `evidencias/finance-tests.txt` | Pendiente |
| AC-27 | Restricciones duras antes del ranking de proveedores | Motor de optimización | MOQ, fecha, stock, presupuesto, producto y vigencia | `evidencias/optimizer-tests.txt` | Pendiente |
| AC-28 | Pesos de ranking suman uno y ausencia de garantía se trata explícitamente | Motor de ranking | Pesos, normalización y criterios ausentes | `tests/unit/test_supplier_score.py` | Pendiente |
| AC-29 | Al menos 50 solicitudes NLP etiquetadas de forma independiente | `tests/nlp/cases.jsonl` | Evaluador accuracy/F1 exactitud numérica | `evidencias/nlp-metrics.json` | Pendiente |
| AC-30 | Workflow deja evidencia saneada sin persistir cuerpos de cliente innecesarios | n8n Executions + auditoría técnica | Confirmar política de retención y metadata `requestId`/`operationId` | `evidencias/n8n-executions/` | Pendiente |
| AC-31 | Primer callback acepta la cotización y escribe todas las filas esperadas | Writer + Sheets `spreadsheets.batchUpdate` | Revisar `Quotes`, detalles, auditoría y reconciliación por manifiesto | `evidencias/quote-persistence.md` | Bloqueado por Google |
| AC-32 | Segundo callback crea pedido; Streamlit actualiza estado y Telegram lo consulta | End-to-end | Orden sin quote aprobado rechazada; orden enlazada y estado consultable | `evidencias/e2e-order.md` | Bloqueado por Docker, Telegram y Google |
| AC-33 | Importar/exportar workflows sin secretos ni IDs de credencial ajenos | `n8n/workflow.json`, `n8n/workflows/` | Parseo, schema y CLI/UI n8n `2.47.3` | `evidencias/workflow-import.md` | Parseo local pendiente; importación bloqueada |
| AC-34 | Repositorio contiene SDD y seis skills específicas | `SPEC.md`, `PLAN.md`, `TASKS.md`, `AGENTS.md`, `skills/` | Momus `OKAY`; validadores SDD/trazabilidad y pruebas negativas | `evidencias/sdd-review.md`, `evidencias/tool-bootstrap.md` | SDD y puerta estructural verificados; app pendiente |
| AC-35 | Contexto de clases 10/11 investigado sin consultar `solucion-referencia` | `docs/CONTEXTO_ACADEMICO.md` | Cotejar las fuentes oficiales citadas | `docs/CONTEXTO_ACADEMICO.md`, `evidencias/sdd-review.md` | Documentado; no se accedió a la solución de referencia |
| AC-36 | Proceso AdventureWorks reproducible y con diccionario de datos | `scripts/etl/`, `docs/DICCIONARIO_DATOS.md` | Hashes del bundle/miembros verificados; transformar y validar relaciones en DAT-02 | `evidencias/etl-provenance.json`, `evidencias/etl-validation.json` | Snapshot descargado y verificado; transformación pendiente |
| AC-37 | Demo en <= 10 minutos y presentación <= 10 diapositivas | `docs/DEMO.md`, `Presentacion.pdf` | Cronometrar guion y contar páginas | `evidencias/demo-run.md` | Pendiente |
| AC-38 | Al menos tres capacidades reales: catálogo, CRM y optimización comercial | Herramientas n8n de catálogo, proveedores/pedidos y motor comercial | Llamar cada capacidad contra datos de prueba y comprobar su fuente | `evidencias/capabilities.md` | Pendiente, integración real bloqueada |
| AC-39 | Scripts reproducibles descargan, normalizan y preparan importación a Sheets | `scripts/etl/`, `scripts/seed/` | Transformación fixture, manifiesto/hash y dry-run de importación | `evidencias/etl-validation.json` | Pendiente |
| AC-40 | Variables de ejemplo y dependencias reproducibles sin credenciales | `.python-version`, `pyproject.toml`, `uv.lock`, `app/requirements.txt`, `app/.env.example`, `.env.example` | `uv lock --check`, `uv sync --all-groups`, export runtime, gates locales y revision de variables secretas | `evidencias/dependencies-and-secrets.md` | Lock/sync/export y gates verificados; escaner automatizado no disponible |
| AC-41 | Una operacion escribe cabecera, detalles e historial en una batch atomica de Sheets | n8n writer + `operation_id` manifest | Respuesta completa, timeout, reconciliación ausente/completa/ambigua | `evidencias/sheets-batch-reconciliation.md` | Bloqueado por Google |
| AC-42 | Admin confirma exactamente el preview, y cliente/proveedor privado se excluyen del prompt/respuesta pública | Webhook preview/commit y proyección allowlist | Cambiar parámetro, solicitar secretos por prompt injection y revisar retención | `tests/security/`, `evidencias/security-results.json` | Pendiente |

## Referencias de requisitos

- Académicos: Clase 10 (`ReAct`, OpenRouter `T=0`, Window Buffer Memory, grounding, herramientas, webhooks y Executions) y Clase 11 (SDD, DNS interno, thin client, confirmación, JSON crudo y PDFs).
- Proyecto final: requisitos obligatorios de n8n, Streamlit, SDD, presentación y demostración incluidos en la solicitud del producto.
- Dominio: AdventureWorks, TRM oficial, optimización bajo restricciones, separación cliente/administrador, CRM y protocolos de seguridad definidos en `SPEC.md`.
