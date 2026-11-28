# PymePilot AI: instrucciones del repositorio

## Proposito y fuente de verdad

Este repositorio implementa el MVP universitario especificado en `SPEC.md`. El caso es una distribuidora colombiana de bicicletas, repuestos y accesorios. `PLAN.md` documenta decisiones. `TASKS.md` y `docs/MATRIZ_TRAZABILIDAD.md` son el registro de trabajo y evidencia. Si el codigo discrepa del SPEC, corregir el codigo o proponer una actualizacion revisada del SPEC antes de continuar.

No consultar, descargar ni copiar `solucion-referencia/` del curso. Los materiales autorizados son Clase 10 y Clase 11 publicadas en el repositorio oficial del curso y enlazadas en `docs/CONTEXTO_ACADEMICO.md`.

## Responsabilidades y limites

- Streamlit solo presenta y recopila acciones administrativas; no escribe directamente en Google Sheets ni contiene reglas de optimizacion.
- n8n valida contratos, identidad, permisos, grounding, reglas comerciales y escrituras. El LLM no puede escribir libremente.
- Google Sheets es la fuente de verdad comercial. PostgreSQL se usa solo para estado tecnico e idempotencia.
- Telegram solo recibe proyecciones de datos con allowlist publica. No exponer costos, proveedores privados, margenes, utilidad, politicas ni datos de otros clientes.
- Los precios historicos de AdventureWorks no son ofertas vigentes. `StandardCost` no es costo real de adquisicion. La informacion sintetica lleva etiqueta y fuente visibles.
- Nunca guardar secretos, datos personales reales o respuestas privadas en fixtures, Git o logs.

## Herramientas y ejecucion

- Python del proyecto: uv `0.13.10` instalado localmente como `./.tools/uv`, con entorno virtual local. No instalar dependencias globalmente ni usar `pip` directamente.
- Bootstrap y entorno: `bash scripts/setup/bootstrap_uv.sh`, luego `make sync`.
- Pruebas: `make test` o `./.tools/uv run pytest`.
- Tipos: `make type` o `./.tools/uv run basedpyright`.
- Estilo: `make lint` y `make format-check`.
- Validacion SDD: `make sdd-check`.
- Export runtime: `make export` genera `app/requirements.txt` desde `uv.lock`.
- Aplicacion: `./.tools/uv run streamlit run streamlit_app.py` desde la raiz del repositorio.
- Workflows: `./.tools/uv run python scripts/verification/validate_workflows.py` cuando exista el validador.
- Compose, cuando Docker este disponible: `make compose-config` antes de `make compose-up`.

Los comandos locales se mantienen en `Makefile`. Una orden no se reporta ejecutada sin salida real. La disponibilidad de Docker depende del host; comprueba cliente y daemon, y registra un bloqueo solo si alguno no esta disponible.

## Convenciones de implementacion

- Leer SPEC, PLAN, tarea y skill pertinente antes de modificar un modulo.
- Cambios Python usan modelos tipados en fronteras, `Decimal` para dinero, funciones puras para reglas, y errores especificos. No usar pandas, `Any`, `cast`, `type: ignore` ni capturas genericas.
- Solicitudes HTTP Python usan `httpx2` configurado con los valores y timeouts de `programming/references/python/httpx2-optimization.md`.
- No trasladar precios, cantidades disponibles, moneda o garantias a partir de suposiciones. Validar fuera del LLM y citar fuente/fecha.
- Los workflows exportados no incluyen IDs de credenciales, nombres de cuentas privadas, tokens o URLs publicas de Codespaces.
- Los contratos admin y customer permanecen separados; cualquier campo nuevo en la salida publica necesita prueba de allowlist.
- Todo cambio de estado persistente o financiero recibe pruebas unitarias de limites y una prueba en su frontera observable.
- Scripts Python autonomos incorporan metadatos PEP 723 y una instruccion de ejecucion; la aplicacion usa las dependencias fijadas en `pyproject.toml` y `uv.lock`.

## Seguridad operativa

- Usar un `.env` local ignorado por Git. Versionar solo `.env.example` sin valores secretos.
- No publicar puertos, activar endpoints externos, crear una hoja de Google, escribir datos externos ni configurar un webhook publico sin autorizacion.
- Compose mantiene PostgreSQL en la red interna. n8n y Streamlit no se exponen como servicios publicos; el port forwarding de Codespaces debe permanecer privado.
- Credenciales OpenRouter, Google y Telegram se asignan manualmente en n8n. Registrar cada bloqueo externo en `docs/LIMITACIONES.md`.
- No realizar compras, pagos, actualizaciones externas ni importaciones de datos en Sheets desde esta sesion.

## Flujo de trabajo, delegacion y evidencia

- Una fila de `TASKS.md` corresponde a una unidad de cambio; actualizarla solo con prueba ejecutada y evidencia guardada.
- Delegar unidades independientes con rutas permitidas, contratos y prueba de aceptacion. No asignar dos agentes a los mismos archivos al mismo tiempo.
- Antes de cerrar una tarea, revisar el diff local, probar comportamiento observable, escanear secretos y comprobar que evidencia/estado coinciden.
- Los casos con fixtures, mocks, JSON valido o captura estatica no prueban una integracion real.
- Para UI, ejecutar la aplicacion real, capturar escritorio y movil, revisar estados y registrar resultados WCAG. Para PDFs, renderizar e inspeccionar cada pagina.
- La solicitud del proyecto autoriza commits locales por incrementos verificados. Antes de cada commit, revisar status/diff/log y ejecutar las pruebas pertinentes. No hacer push ni publicar remotes.
