# Limitaciones y bloqueos

Actualizado: 2026-11-26

| Elemento | Estado observado | Efecto | Como cerrar |
|---|---|---|---|
| Docker / Compose | CLI no instalado en el host; YAML Compose y JSON Dev Container pasan parseo local | No se ha ejecutado `docker compose config`, build ni inicio/health de servicios | Ejecutar los gates Docker en un host autorizado con Docker |
| `uv` y dependencias Python | uv `0.13.10` en `.tools/`; lock y entorno local sincronizados con Python `3.14.4` | Se ejecutan gates locales; no hay aun codigo de app, Streamlit ni generacion PDF | Implementar la app y validar su superficie cuando exista |
| OpenRouter | Catalogo publico comprobado; API key ausente | No se ha ejecutado una conversacion real con el modelo | Configurar credencial manual en n8n y probar el workflow publicado |
| Google Sheets | Credencial y hoja de prueba autorizada ausentes | No hay lectura, escritura ni persistencia externa verificada | Crear/configurar Sheet de prueba con autorizacion del propietario; importar solo despues de confirmacion explicita |
| Telegram | Bot token ausente; el poller privado y su reenvio interno aun no estan implementados | No hay update, callback ni consulta end-to-end real | Implementar polling saliente con cursor/dedupe, configurar token en secreto y probar con bot de prueba |
| Webhook de Telegram | Telegram Trigger exige HTTPS alcanzable; no hay autorizacion para abrir puerto publico | El proyecto no configura webhook publico | Mantener polling privado. Solo habilitar Trigger en otro entorno con autorizacion explicita y una ruta aislada |
| LSP | Daemon no alcanza socket configurado | `lsp_diagnostics` no puede emitir resultado | Reintentar cuando el daemon este disponible; ejecutar ademas herramientas locales del proyecto |
| AdventureWorks ETL | Bundle raw descargado e integridad de manifiesto, partes, ZIP y miembros seleccionados verificada | No se afirma cobertura transformada ni oferta comercial vigente | Ejecutar DAT-02, validar joins/gaps y guardar reporte; no importar a Sheets |
| Validacion con empresa | No se aportaron datos ni permisos de una pyme real | PymePilot se presenta como prototipo academico con escenario y ofertas sinteticos | No afirmar validacion real sin evidencia y autorizacion |
| Interfaz y documentos | Aun no implementados ni renderizados | No existe resultado de QA visual ni prueba de PDFs | Ejecutar Streamlit, capturar la matriz visual y renderizar/inspeccionar todas las paginas |

## Evidencia que si existe

- `evidencias/DIAGNOSTICO_ENTORNO.md`: recursos y herramientas observadas al iniciar.
- `evidencias/tool-bootstrap.md`: bootstrap uv y puerta estructural SDD.
- `evidencias/dependencies-and-secrets.md`: lock, sincronizacion, export y gates Python locales.
- `evidencias/compose-config.md`: imagenes fijadas, parseo estatico y bloqueo por ausencia de Docker.
- `evidencias/app-bootstrap.md`: estado del bootstrap de app y servicios; Docker sigue bloqueado.
- `evidencias/etl-provenance.json`: manifiesto, commits, licencias, partes y hashes del snapshot AdventureWorks.
- `evidencias/trm-muestra-2026-11-26.json`: respuesta publica observada del endpoint TRM y los nombres de campos.
- `evidencias/openrouter-model-check.md`: presencia del modelo candidato y soporte de tool calling en el catalogo publico, sin llamada real.

La presencia de workflows JSON, fixtures, llamadas de catalogo o documentacion no se considera prueba de integracion real con n8n, OpenRouter, Sheets o Telegram.
