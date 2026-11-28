# PymePilot AI

Proyecto academico de PLN para una distribuidora colombiana de bicicletas, repuestos y accesorios. Propone un agente n8n con grounding y reglas deterministas, Telegram para clientes y Streamlit como CRM administrativo.

## Estado actual

El repositorio contiene la especificacion SDD, cuatro workflows exportados de n8n, el esquema tecnico PostgreSQL, un validador de workflows, el ETL de AdventureWorks, un formateador para las doce hojas y las dependencias fijadas. El bundle original de AdventureWorks esta descargado en `data/raw/` (ignorado por Git), con hashes verificados.

En la verificacion local del 27 de noviembre de 2026, Docker Compose construyo la imagen del workspace y levanto PostgreSQL, n8n `2.47.3` y el workspace. Se aplico el esquema tecnico, se importaron cuatro workflows inactivos y se comprobo la conexion interna `workspace -> n8n:5678`. El ETL genero doce pestanas con 260 productos filtrados; los valores AdventureWorks siguen etiquetados como historicos y no se importaron a Google Sheets.

El CRM Streamlit ya tiene login, dashboard, registros y estadisticas de solo lectura. La matriz de navegador cubre 320/390 px, 1440/1920 px y ambos temas. La llamada real desde el CRM al workflow local Admin CRM Read devolvio HTTP 404 porque los workflows siguen inactivos; esto no demuestra lectura de Google Sheets. El propietario informo que configuro credenciales de OpenRouter, Google Sheets y Telegram despues de la verificacion inicial; no se leyo `.env` ni se probaron esas conexiones. Evidencia en `evidencias/runtime-verification.md` y `evidencias/crm-qa/visual-qa.md`.

**PymePilot aun no esta completo:** falta el optimizador comercial conectado a propuestas/TRM persistida, la UI CRM-02 de escritura y asistente, el poller privado de Telegram, la evaluacion NLP de 50 casos, PDFs renderizados e inspeccionados, la presentacion de hasta diez diapositivas y pruebas end-to-end con servicios reales autorizados. Las pruebas con fixtures y el codigo de workflows no acreditan esas integraciones.

## Arquitectura prevista

- Google Sheets es la fuente de verdad comercial.
- PostgreSQL se reserva para estado tecnico, propuestas pendientes, deduplicacion e idempotencia.
- n8n mantiene agentes, grounding, validaciones, permisos, memoria y escrituras.
- Streamlit se comunica con n8n por DNS interno Compose (`http://n8n:5678`).
- Telegram es la interfaz de cliente. El plan evita publicar puertos; propone polling privado mientras no haya autorizacion para un webhook HTTPS publico.
- AdventureWorks es historico. Las ofertas de bicicleta que no existan en el dataset seran sinteticas y etiquetadas, no precios vigentes.

## Documentacion

- `SPEC.md`: problema, alcance e historias de usuario.
- `PLAN.md`: arquitectura, datos, seguridad y estrategia de pruebas.
- `TASKS.md`: tareas, dependencias y evidencia.
- `docs/MATRIZ_TRAZABILIDAD.md`: relacion entre requisitos y pruebas.
- `docs/CONTEXTO_ACADEMICO.md`: materiales de Clase 10 y 11 consultados.
- `docs/DICCIONARIO_DATOS.md`: procedencia y campos del modelo empresarial.
- `docs/LIMITACIONES.md`: estado de dependencias y pruebas externas.
- `evidencias/dependencies-and-secrets.md`: resolucion y gates de Python.
- `evidencias/tool-bootstrap.md`: instalacion local de uv y validadores SDD.
- `skills/`: seis procedimientos reutilizables de PymePilot.
- `evidencias/`: verificaciones locales, procedencia y consultas publicas.

## Entorno de desarrollo

El proyecto fija dependencias Python con uv local en `.tools/uv`; el entorno virtual y la cache quedan dentro del checkout e ignorados por Git:

```bash
bash scripts/setup/bootstrap_uv.sh
make sync
./.tools/uv run --script scripts/setup/bootstrap_local_env.py
make export
make test
make type
make lint
make format-check
make sdd-check
make compose-config  # requiere Docker
```

La resolucion, sincronizacion de dependencias y export runtime a `app/requirements.txt` ya se comprobaron con Python 3.14.4. Antes de Compose, copia `.env.example` a `.env` y define el password local de PostgreSQL y la clave de cifrado n8n; `.env` esta ignorado por Git. No crear una hoja ni importar datos reales hasta tener autorizacion del propietario. El servicio Streamlit usa el profile `app` y el lanzador `streamlit_app.py`. Para ejecutarlo localmente desde la raiz: `./.tools/uv run streamlit run streamlit_app.py`.

## Licencia y datos

El codigo de este proyecto se ofrece bajo MIT. AdventureWorks conserva su atribucion/licencia y su naturaleza de datos historicos. Los datos complementarios sinteticos se identifican en su campo `source` y en las vistas.
