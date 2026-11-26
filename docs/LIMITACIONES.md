# Limitaciones y bloqueos

Actualizado: 2026-11-26

| Elemento | Estado observado | Efecto | Como cerrar |
|---|---|---|---|
| Docker / Compose | CLI no instalado en el host | No se pueden levantar ni validar los servicios en este equipo | Ejecutar `docker compose config` y levantar servicios en Docker/Codespaces autorizado |
| `uv` y dependencias Python | No presentes al inicio; paquetes del proyecto aun no instalados | No se han ejecutado pytest, Streamlit ni generacion PDF | Instalar `uv` local al proyecto y sincronizar desde `pyproject.toml` |
| OpenRouter | Catalogo publico comprobado; API key ausente | No se ha ejecutado una conversacion real con el modelo | Configurar credencial manual en n8n y probar el workflow publicado |
| Google Sheets | Credencial y hoja de prueba autorizada ausentes | No hay lectura, escritura ni persistencia externa verificada | Crear/configurar Sheet de prueba con autorizacion del propietario; importar solo despues de confirmacion explicita |
| Telegram | Bot token y webhook HTTPS autorizado ausentes | No hay update, callback ni consulta end-to-end real | Configurar bot y endpoint HTTPS autorizado; no abrir puertos publicos desde esta sesion |
| Webhook de Telegram | Telegram Trigger necesita HTTPS alcanzable; no hay Compose ni puerto publico autorizado | No se activa ni declara operativa la interfaz Telegram | Preferir webhook privado solo cuando exista endpoint autorizado. En otro entorno, documentar polling con cursor/deduplicacion y probarlo antes de marcarlo listo |
| Git | Directorio no inicializado como repositorio | No se han creado commits | Inicializar y crear commits locales solo tras tests/evidencia por incremento; sin push |
| LSP | Daemon no alcanza socket configurado | `lsp_diagnostics` no puede emitir resultado | Reintentar cuando el daemon este disponible; ejecutar ademas herramientas locales del proyecto |
| AdventureWorks ETL | Fuentes y relaciones investigadas; aun no se ha descargado el snapshot | No se afirma cantidad de productos ni cobertura real | Descargar version fijada, comprobar hashes, ejecutar ETL y guardar reporte |
| Validacion con empresa | No se aportaron datos ni permisos de una pyme real | PymePilot se presenta como prototipo academico con escenario y ofertas sinteticos | No afirmar validacion real sin evidencia y autorizacion |
| Interfaz y documentos | Aun no implementados ni renderizados | No existe resultado de QA visual ni prueba de PDFs | Ejecutar Streamlit, capturar la matriz visual y renderizar/inspeccionar todas las paginas |

## Evidencia que si existe

- `evidencias/DIAGNOSTICO_ENTORNO.md`: recursos y herramientas observadas al iniciar.
- `evidencias/trm-muestra-2026-11-26.json`: respuesta publica observada del endpoint TRM y los nombres de campos.
- `evidencias/openrouter-model-check.md`: presencia del modelo candidato y soporte de tool calling en el catalogo publico, sin llamada real.

La presencia de workflows JSON, fixtures, llamadas de catalogo o documentacion no se considera prueba de integracion real con n8n, OpenRouter, Sheets o Telegram.
