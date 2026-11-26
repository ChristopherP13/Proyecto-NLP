# PymePilot AI: tareas SDD

Una tarea se marca completa solo cuando existe la prueba indicada y la evidencia está guardada en `evidencias/`. Una prueba con fixture no prueba una integración real. Los bloqueos de Docker, Google, OpenRouter o Telegram se anotan como tales y no se cambian a completos por existir código.

| ID | Objetivo | Dependencias | Archivos | Pruebas requeridas | Evidencia | Estado |
|---|---|---|---|---|---|---|
| SDD-01 | Definir alcance, usuarios, contratos mínimos y aceptación | Investigación directa | `SPEC.md` | Revisión de requisitos frente al encargo | `SPEC.md` | Completada, contenido inspeccionado |
| SDD-02 | Cerrar topología, límites de confianza, persistencia y verificación | SDD-01; agente plan | `PLAN.md` | Revisión crítica independiente Momus y Oracle | `evidencias/sdd-review.md` | En curso, revisión pendiente |
| SDD-03 | Relacionar requisitos con código, pruebas y pruebas bloqueadas | SDD-01, borrador SDD-02 | `docs/MATRIZ_TRAZABILIDAD.md` | Cada requisito tiene propietario y evidencia prevista | `docs/MATRIZ_TRAZABILIDAD.md` | Completada como matriz inicial; actualizar tras revisiones |
| SDD-04 | Documentar comandos, secretos, calidad y reglas de cambios | SDD-02 | `AGENTS.md` | Comandos verificables tras crear entorno | `evidencias/agents-check.md` | Pendiente |
| SDD-05 | Escribir procedimientos reutilizables del dominio | SDD-02 | `skills/*/SKILL.md` | Revisión de contratos y límites por skill | Lista de skills | Pendiente |
| DAT-01 | Fijar versión AdventureWorks, origen y hashes | SDD-02 | `scripts/etl/`, `data/README.md` | Hashes, esquema y relaciones; licencia documentada | `evidencias/etl-provenance.json` | Pendiente |
| DAT-02 | Filtrar bicicletas y validar relaciones producto-proveedor/inventario | DAT-01 | `scripts/etl/`, `data/processed/` | IDs, referencias, tipos, productos sin proveedor y filas descartadas | `evidencias/etl-validation.json` | Pendiente |
| DAT-03 | Separar importación a Sheets de datos sintéticos | DAT-02 | `scripts/etl/`, `scripts/seed/`, `contracts/` | Importación con confirmación; fuente y moneda obligatorias | `evidencias/sheets-import.md` | Pendiente, escritura externa no autorizada |
| DOM-01 | Implementar política monetaria Decimal y límites matemáticos | Contratos, diccionario de datos | `app/services/commercial.py`, `tests/unit/` | Costo, utilidad, margen, precio mínimo, descuento y límites | Salida pytest | Pendiente |
| DOM-02 | Obtener TRM por fecha y preservar su evidencia | Contrato TRM | `app/services/trm.py`, `tests/unit/`, `tests/integration/` | Campos reales, vigencia, fechas límite, fallo y caché | Fixtures y resultado TRM real | Pendiente, endpoint externo se probará aparte |
| DOM-03 | Filtrar restricciones y ordenar proveedores determinísticamente | DOM-01, DAT-02 | `app/services/optimizer.py`, `tests/unit/` | Ofertas no vigentes, presupuesto, margen, MOQ, fecha y empate | Salida pytest | Pendiente |
| NLP-01 | Evaluar 50 solicitudes preetiquetadas | SPEC y contratos | `tests/nlp/cases.jsonl`, `scripts/verification/evaluate_nlp.py` | Accuracy, F1 y exactitud numérica reproducibles | `evidencias/nlp-metrics.json` | Pendiente |
| SEC-01 | Definir estado técnico PostgreSQL con dedupe `(bot_id, update_id)`, previews admin y manifiesto de operación | PLAN, contratos | `n8n/postgres/`, `tests/integration/` | Unicidad, leases, transición de sesión y reclamo concurrente | Resultado con PostgreSQL real | Pendiente, requiere Docker |
| SEC-02 | Aplicar ownership y allowlists antes del contexto LLM y antes de entrega pública | SEC-01, DOM-03 | `n8n/tools/`, `contracts/v1/`, `tests/security/` | Prompt injection, pedido de tercero, identidad/rol manipulado y proyección privada | `evidencias/security-results.json` | Pendiente |
| SEC-03 | Implementar dos callbacks separados, `quote` y `order`, ligados a snapshot, usuario/chat/sesión/acción/version/expiración | SEC-01, SEC-02 | `n8n/workflows/`, `tests/security/` | Rechazo de replay, acción equivocada, expirado, sesión/cliente cruzado, términos alterados y libre "sí" | `evidencias/confirmation-tests.json` | Pendiente |
| N8N-01 | Crear contrato administrativo con respuesta `output` | Contratos | `n8n/workflow.json`, `contracts/v1/` | Parseo, importación con n8n `2.47.3`, errores 4xx y 5xx | JSON importado y ejecución | Pendiente, requiere runtime |
| N8N-02 | Crear agente con OpenRouter T=0, memoria y herramientas restrictivas | N8N-01, SEC-02 | `n8n/workflow.json`, `n8n/README.md` | Inspección de nodos y consulta con grounding | Ejecución con OpenRouter real | Pendiente, requiere credencial |
| N8N-03 | Crear escritor serializado con batch Sheets de cabecera/detalles/auditoría y reconciliación por manifiesto | SEC-01, SEC-03 | `n8n/workflows/sheets-writer.json` | Fallo previo, timeout ambiguo, batch completo, duplicado y lote incompleto | Ejecución contra Sheet de prueba | Pendiente, requiere Docker y Google |
| TG-01 | Implementar ingreso privado por polling, registro, sesiones y dedupe por bot/update | SEC-01, SEC-02 | `scripts/telegram/poller.py`, `n8n/workflows/telegram-customer.json` | `/start`, `/nuevo`, callback, update repetido, crash/retoma y sesiones aisladas | Capturas y ejecuciones Telegram reales | Pendiente, requiere token |
| TG-02 | Confirmar cotización y pedido en acciones/botones separados | SEC-03, TG-01 | `n8n/workflows/telegram-customer.json` | Acción, actor, chat, sesión, snapshot, versión, vencimiento y replay | Registro Telegram real y filas Sheet | Pendiente, requiere token y Google |
| CRM-01 | Construir dashboard y listados administrativos | N8N-01 | `app/app.py`, `app/pages/`, `app/services/` | Estados vacíos, cargando, error, filtros y respuesta real | Capturas navegador | Pendiente |
| CRM-02 | Añadir formularios de escritura confirmada y asistente con evidencia | CRM-01, SEC-03 | `app/pages/`, `app/services/` | Sin confirmación no hay request; JSON crudo sanitizado | Captura y request observado | Pendiente |
| DOC-01 | Generar cotización pública e informe interno separados | CRM-01 | `app/services/reports.py`, `tests/unit/` | PDF extraíble, sin campos privados públicos y páginas inspeccionadas | PDFs y renders en `evidencias/` | Pendiente |
| DOC-02 | Crear presentación de máximo diez diapositivas y fuente | SDD-02, resultados medidos | `Presentacion.pdf`, `presentacion/` | Diez páginas como máximo, texto y render revisados | PDF y fuente | Pendiente |
| INT-01 | Probar comunicación Compose, n8n y Streamlit por DNS interno | Infraestructura, N8N-01, CRM-01 | `docker-compose.yml`, `evidencias/` | Compose healthy y POST a `http://n8n:5678` | Logs y respuesta HTTP | Pendiente, Docker ausente en el equipo |
| INT-02 | Probar Sheets, OpenRouter y Telegram con credenciales de prueba | INT-01, N8N-02, N8N-03, TG-02 | `evidencias/` | Una prueba real por servicio, sin credenciales guardadas | Evidencia redacted por servicio | Pendiente, credenciales ausentes |
| QA-01 | Ejecutar suite, seguridad, navegador y matriz de aceptación | Tareas anteriores | `tests/`, `evidencias/`, matriz | Pruebas relevantes limpias y casos bloqueados identificados | `evidencias/qa-final.md` | Pendiente |
| REL-01 | Completar README, límites, demo y estado Git local | QA-01 | `README.md`, `docs/`, Git | Pasos reproducibles, secretos ausentes, commit solo tras checks | `evidencias/release-check.md` | Pendiente |

## Dependencias externas

- Las credenciales se configuran manualmente en n8n o en secretos locales; nunca se piden al agente ni se escriben en archivos versionados.
- La confirmación para abrir un puerto públicamente no está concedida. El bot con webhook solo se valida cuando exista endpoint HTTPS autorizado. Si el entorno no puede recibirlo, `docs/LIMITACIONES.md` describe polling controlado; la integración real sigue pendiente hasta probarla.
- Las escrituras a Sheets usan una hoja de pruebas autorizada. Esta sesión no realiza altas, cambios ni importaciones en cuentas externas.
