# Limitaciones y bloqueos

Actualizado: 2026-11-27

| Elemento | Estado observado | Efecto | Como cerrar |
|---|---|---|---|
| Docker / Compose | Docker `29.10.1`, Compose `5.8.0`; config, build y `up --wait` pasan; PostgreSQL/n8n saludables y workspace activo | Dev Container aun no abierto desde VS Code; Streamlit no inicia porque falta `app/app.py` | Completar CRM, ejecutar su profile y validar Dev Container visualmente |
| `uv` y dependencias Python | uv `0.13.10` en `.tools/`; lock y entorno local sincronizados con Python `3.14.4` | Se ejecutan gates locales; no hay aun codigo de app, Streamlit ni generacion PDF | Implementar la app y validar su superficie cuando exista |
| OpenRouter | Catalogo publico comprobado; API key ausente | No se ha ejecutado una conversacion real con el modelo | Configurar credencial manual en n8n y probar el workflow publicado |
| Google Sheets | Credencial y hoja de prueba autorizada ausentes | No hay lectura, escritura ni persistencia externa verificada | Crear/configurar Sheet de prueba con autorizacion del propietario; importar solo despues de confirmacion explicita |
| TRM Socrata | GET publico validado el 2026-11-27 para la fecha Bogotá; respuesta `3630.89 COP`, vigencia 2026-11-26 a 2026-11-27 | No hay caché de tasa ni persistencia de TRM en Quotes; el workflow sigue inactivo | Añadir caché con vigencia y guardar tasa/fuente/intervalo en cada cotización confirmada |
| Telegram | Token ausente; el workflow de ingreso se importo inactivo; el poller privado y su reenvio interno aun no estan implementados | No hay update, callback ni consulta end-to-end real | Implementar polling saliente con cursor/dedupe, configurar token en secreto y probar con bot de prueba |
| Webhook de Telegram | Telegram Trigger exige HTTPS alcanzable; no hay autorizacion para abrir puerto publico | El proyecto no configura webhook publico | Mantener polling privado. Solo habilitar Trigger en otro entorno con autorizacion explicita y una ruta aislada |
| LSP | Daemon OpenCode no alcanza su socket: el log registra `EADDRINUSE`; hay proceso, pero no listener | `lsp_diagnostics` no puede emitir resultado | Requiere reparar el daemon/socket global; se usaron Ruff y BasedPyright del entorno UV sin modificar configuracion global |
| AdventureWorks ETL | Bundle raw verificado y transformado localmente en doce CSV; 260 productos, 104 proveedores historicos, cuatro ofertas sinteticas y cero filas huerfanas en las relaciones reportadas | No se importo a Sheets; no representa inventario, costos ni ofertas vigentes | Revisar `evidencias/etl-validation.json`; importar solo despues de autorizacion explicita |
| Validacion con empresa | No se aportaron datos ni permisos de una pyme real | PymePilot se presenta como prototipo academico con escenario y ofertas sinteticos | No afirmar validacion real sin evidencia y autorizacion |
| Interfaz y documentos | Streamlit, PDFs y presentacion siguen sin implementarse | No existe resultado de QA visual ni prueba de PDFs | Implementar la app, capturar la matriz visual y renderizar/inspeccionar todas las paginas |

## Evidencia que si existe

- `evidencias/DIAGNOSTICO_ENTORNO.md`: recursos y herramientas observadas al iniciar.
- `evidencias/tool-bootstrap.md`: bootstrap uv y puerta estructural SDD.
- `evidencias/dependencies-and-secrets.md`: lock, sincronizacion, export y gates Python locales.
- `evidencias/compose-config.md`: imagenes fijadas, parseo estatico y bloqueo por ausencia de Docker.
- `evidencias/app-bootstrap.md`: evidencia inicial del 2026-11-26; el estado actual de Docker y n8n esta en `evidencias/runtime-verification.md`.
- `evidencias/runtime-verification.md`: Compose, salud, DNS interno, esquema PostgreSQL e importacion de workflows inactivos verificados el 2026-11-27.
- `evidencias/etl-provenance.json`: manifiesto, commits, licencias, partes y hashes del snapshot AdventureWorks.
- `evidencias/trm-muestra-2026-11-26.json`: respuesta publica observada del endpoint TRM y los nombres de campos.
- `evidencias/openrouter-model-check.md`: presencia del modelo candidato y soporte de tool calling en el catalogo publico, sin llamada real.

La presencia de workflows JSON, fixtures, llamadas de catalogo o documentacion no se considera prueba de integracion real con n8n, OpenRouter, Sheets o Telegram.
