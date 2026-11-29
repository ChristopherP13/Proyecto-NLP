# Limitaciones y bloqueos

Actualizado: 2026-11-29

| Elemento | Estado observado | Efecto | Como cerrar |
|---|---|---|---|
| Docker / Compose / Dev Container | Docker `29.10.1`, Compose `5.8.0`/`5.8.1` activos; PostgreSQL, n8n `2.47.3` y Streamlit (`--profile app`) saludables en red interna y `127.0.0.1:8501`/`5678`; perfil opcional `telegram` validado en `compose config` | Dev Container aún no abierto desde VS Code | Abrir y validar el Dev Container manualmente si el equipo lo requiere |
| Escrituras en Google Sheets (`N8N-03`) | Lectura real de las 8 pestañas (`Products`, `Suppliers`, `SupplierOffers`, `Inventory`, `Quotes`, `Orders`, `CommercialPolicies`, `Audit`) verificada vía `/webhook/v1/admin/read`; el escritor serializado está activo pero no ejecutado | No se realizó escritura real en Sheets en esta sesión por restricción operativa (`AGENTS.md`) | Ejecutar prueba de escritura controlada en una hoja sandbox con confirmación explícita |
| Telegram Bot API (`TG-01`, `TG-02`) | Poller privado en vivo (`telegram-poller`) + `telegram-customer.json` publicados en n8n `2.47.3` (`14 passed` en `test_telegram_poller.py`); verificados en vivo `/start`, `/ayuda`, `/pedidos`, `/nuevo` con 3 sesiones rotadas, grounding `Products` + TRM y rechazo de prompt injection/texto libre | Aún no se ejecuta en vivo el flujo completo de botones inline `quote` -> `order` hasta Sheets sandbox | Probar en vivo el ciclo de propuesta con botones `quote` -> `order` cuando se autorice escritura en Sheets sandbox (`N8N-03`) |
| Webhook de Telegram | Telegram Trigger exige HTTPS alcanzable; no hay autorización para abrir puertos públicos | El proyecto mantiene polling saliente privado sin exposición pública | Conservar polling privado salvo autorización explícita en un entorno aislado |
| Evaluación NLP (`NLP-01`) | Evaluador determinista offline (`evaluate_nlp.py`) ejecutado sobre 50 casos fijados (`evidencias/nlp-metrics.json`) | Mide el baseline determinista en Python, distinto de la precisión del modelo OpenRouter en conversaciones libres | Complementar con evaluación de LLM sobre muestras reales si se requiere comparar contra el agente n8n |
| TRM Socrata (`DOM-02`) | Consultas GET públicas reales (`3630.89 COP`), caché TTL PostgreSQL (`003_trm_cache.sql` probada en vivo), servicio `TrmService` y persistencia en manifiesto `Quotes` verificados | Escritura real de `Quotes` en Sheets queda sujeta a autorización `N8N-03` | Validar escritura final en `Quotes` al habilitar pruebas controladas sobre hoja sandbox |
| Control de acceso multiusuario interno (`RBAC`) | Streamlit aplica autenticación multiusuario por rol (`admin`, `operator`, `viewer`) sobre almacén local `0o600` (`scrypt`) con proyección de vistas/campos y descargas PDF diferenciadas (`admin` ambos PDFs, `operator` solo cotización pública); n8n valida únicamente el token de servicio compartido (`X-Pyme-Token`) | La separación de permisos entre `admin`, `operator` y `viewer` se aplica en la capa de sesión y proyección de Streamlit, sin validación por usuario/rol dentro de los webhooks de n8n todavía | Propagar actor/rol firmado desde Streamlit hacia n8n cuando se habiliten rutas de escritura (`CRM-02`) |
| Interfaz Streamlit y PDFs | CRM completo + `DOC-01` completado (`reports.py`, descargas por rol en `records.py`, `inspect_pdfs.py`, `evidencias/pdf-publico/` y `evidencias/pdf-interno/` renderizados e inspeccionados); falta capturar nuevas vistas CRM en navegador y crear presentación (`DOC-02`) | Sin capturas de navegador posteriores al último rediseño ni `Presentacion.pdf` | Tomar capturas en navegador con sesión iniciada y ejecutar `DOC-02` |
| Validación con empresa | No se aportaron datos ni permisos de una pyme real | PymePilot se presenta como prototipo académico con catálogo AdventureWorks histórico y ofertas `synthetic_demo` | Mantener etiquetas de procedencia visibles y no afirmar validación empresarial real |

## Evidencia verificada hasta 2026-11-29

- `evidencias/DIAGNOSTICO_ENTORNO.md`: recursos y herramientas observadas al iniciar.
- `evidencias/tool-bootstrap.md`: bootstrap uv y puerta estructural SDD.
- `evidencias/dependencies-and-secrets.md`: lock, sincronización, export y gates Python locales.
- `evidencias/runtime-verification.md`: Compose, salud, DNS interno, migraciones PostgreSQL y pruebas Node (`89 passed` en suite actualizada).
- `evidencias/sec01-postgres-concurrency.md`: 5 pruebas persistentes contra PostgreSQL real validando dedupe concurrente `(bot_id, update_id)`, carrera de reserva/lease, fencing, recuperación tras `docker compose restart postgres` y caché TTL `trm_cache`.
- `evidencias/dom02-trm-cache.md`: verificación de `003_trm_cache.sql`, `TrmService` fail-closed y persistencia TRM en `Quotes`.
- `evidencias/pdf-publico/` y `evidencias/pdf-interno/`: PDFs demo público (1 pág.) e interno (2 págs.), reportes `inspection.json` (`inspect_pdfs.py`) y renders PNG verificados visualmente.
- `evidencias/tg01-poller-check.md`: 14 pruebas offline de `scripts/telegram/poller.py` + verificación controlada en vivo con el bot (`TG-01`, `/start`, `/nuevo`, grounding `Products` + TRM y bloqueo de prompt injection).
- `evidencias/n8n-admin-write-check.md`: contratos JSON Schema `v1` (`admin-chat`, `admin-write`) y verificación en vivo de `/webhook/v1/admin/write` (`401`, `422`, `200 preview`, `409 PREVIEW_MISMATCH`) sin mutaciones externas en Google Sheets, además de suite `tests/security/` (`9 passed`) y productores `quote`/`order` en `telegram-customer.json`.
- `evidencias/live-integration-2026-11-28.md`: lectura CRM real en Google Sheets (`admin/read`), rechazo fail-closed HTTP `401`, y chat administrativo real con OpenRouter `T=0`, memoria y aislamiento de sesión (`admin/chat`).
- `evidencias/optimizer-tests.txt`: 9 pruebas unitarias del optimizador y scoring (`DOM-03`).
- `evidencias/nlp-metrics.json`: métricas reproducibles del baseline offline sobre 50 casos (`NLP-01`).
- `evidencias/trm-muestra-2026-11-27.json` y `evidencias/trm-muestra-2026-11-28.json`: respuestas reales del endpoint público TRM.
- `evidencias/etl-provenance.json` y `evidencias/etl-validation.json`: manifiesto, hashes y validación AdventureWorks.
