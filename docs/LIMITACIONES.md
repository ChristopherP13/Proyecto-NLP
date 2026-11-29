# Limitaciones y bloqueos

Actualizado: 2026-11-28

| Elemento | Estado observado | Efecto | Como cerrar |
|---|---|---|---|
| Docker / Compose / Dev Container | Docker `29.10.1`, Compose `5.8.0` activos; PostgreSQL, n8n `2.47.3` y Streamlit (`--profile app`) saludables en red interna y `127.0.0.1:8501`/`5678` | Dev Container aún no abierto desde VS Code | Abrir y validar el Dev Container manualmente si el equipo lo requiere |
| Escrituras en Google Sheets (`N8N-03`) | Lectura real de las 8 pestañas (`Products`, `Suppliers`, `SupplierOffers`, `Inventory`, `Quotes`, `Orders`, `CommercialPolicies`, `Audit`) verificada vía `/webhook/v1/admin/read`; el escritor serializado está activo pero no ejecutado | No se realizó escritura real en Sheets en esta sesión por restricción operativa (`AGENTS.md`) | Ejecutar prueba de escritura controlada en una hoja sandbox con confirmación explícita |
| Telegram Bot API (`TG-01`, `TG-02`) | Credencial local ligada en n8n y workflow publicado; el poller privado y las pruebas interactivas por chat real siguen pendientes | No se ha ejecutado actualización, callback `quote`/`order` ni respuesta real en Telegram | Iniciar el poller privado con bot de pruebas y validar `/start`, `/nuevo` y callbacks separados |
| Webhook de Telegram | Telegram Trigger exige HTTPS alcanzable; no hay autorización para abrir puertos públicos | El proyecto mantiene polling saliente privado sin exposición pública | Conservar polling privado salvo autorización explícita en un entorno aislado |
| Evaluación NLP (`NLP-01`) | Evaluador determinista offline (`evaluate_nlp.py`) ejecutado sobre 50 casos fijados (`evidencias/nlp-metrics.json`) | Mide el baseline determinista en Python, distinto de la precisión del modelo OpenRouter en conversaciones libres | Complementar con evaluación de LLM sobre muestras reales si se requiere comparar contra el agente n8n |
| TRM Socrata (`DOM-02`) | Consultas GET públicas reales validadas para `2026-11-27` y `2026-11-28` (`3630.89 COP`) | Falta caché TTL en PostgreSQL y persistencia de la instantánea TRM al confirmar `Quotes` | Añadir caché con vigencia y validar persistencia al habilitar escritura controlada en `Quotes` |
| Control de acceso multiusuario interno (`RBAC`) | Streamlit aplica autenticación multiusuario por rol (`admin`, `operator`, `viewer`) sobre almacén local `0o600` (`scrypt`) con proyección de vistas/campos y módulo exclusivo de usuarios para `admin`; n8n valida únicamente el token de servicio compartido (`X-Pyme-Token`) | La separación de permisos entre `admin`, `operator` y `viewer` se aplica en la capa de sesión y proyección de Streamlit, sin validación por usuario/rol dentro de los webhooks de n8n todavía | Propagar actor/rol firmado desde Streamlit hacia n8n cuando se habiliten rutas de escritura (`CRM-02`) |
| Interfaz Streamlit y PDFs | Dashboard (catálogo + periodo), Registros tabular/ficha sin JSON crudo, Estadísticas (catálogo/ofertas + diario), Usuarios (`admin`), Asistente con evidencia JSON y Operaciones (`CRM-02`) con selectores vivos, pestaña `Eliminar / Dar de baja` y vista previa aislada verificados en `AppTest` (`9 passed` en `test_crm_write_and_assistant.py`, `121 passed` suite local) + `/_stcore/health` `ok`; falta capturar nuevas vistas y generar renders de PDFs (`DOC-01`, `DOC-02`) | Sin capturas de navegador posteriores al último rediseño ni PDFs/presentación finales | Tomar capturas en navegador con sesión iniciada y ejecutar `DOC-01`/`DOC-02` (`inspect_pdfs.py` + `pdftoppm`) |
| Validación con empresa | No se aportaron datos ni permisos de una pyme real | PymePilot se presenta como prototipo académico con catálogo AdventureWorks histórico y ofertas `synthetic_demo` | Mantener etiquetas de procedencia visibles y no afirmar validación empresarial real |

## Evidencia verificada hasta 2026-11-28

- `evidencias/DIAGNOSTICO_ENTORNO.md`: recursos y herramientas observadas al iniciar.
- `evidencias/tool-bootstrap.md`: bootstrap uv y puerta estructural SDD.
- `evidencias/dependencies-and-secrets.md`: lock, sincronización, export y gates Python locales.
- `evidencias/runtime-verification.md`: Compose, salud, DNS interno, migraciones PostgreSQL y pruebas Node (`85 passed`).
- `evidencias/sec01-postgres-concurrency.md`: 4 pruebas persistentes contra PostgreSQL real validando dedupe concurrente `(bot_id, update_id)`, carrera de reserva/lease, fencing y recuperación tras `docker compose restart postgres`.
- `evidencias/n8n-admin-write-check.md`: contratos JSON Schema `v1` (`admin-chat`, `admin-write`) y verificación en vivo de `/webhook/v1/admin/write` (`401`, `422`, `200 preview`, `409 PREVIEW_MISMATCH`) sin mutaciones externas en Google Sheets, además de suite `tests/security/` (`9 passed`) y productores `quote`/`order` en `telegram-customer.json` (`86 passed` en runtime Node).
- `evidencias/live-integration-2026-11-28.md`: lectura CRM real en Google Sheets (`admin/read`), rechazo fail-closed HTTP `401`, y chat administrativo real con OpenRouter `T=0`, memoria y aislamiento de sesión (`admin/chat`).
- `evidencias/optimizer-tests.txt`: 9 pruebas unitarias del optimizador y scoring (`DOM-03`).
- `evidencias/nlp-metrics.json`: métricas reproducibles del baseline offline sobre 50 casos (`NLP-01`).
- `evidencias/trm-muestra-2026-11-27.json` y `evidencias/trm-muestra-2026-11-28.json`: respuestas reales del endpoint público TRM.
- `evidencias/etl-provenance.json` y `evidencias/etl-validation.json`: manifiesto, hashes y validación AdventureWorks.
