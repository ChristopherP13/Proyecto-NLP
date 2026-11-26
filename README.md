# PymePilot AI

Proyecto academico de PLN para una distribuidora colombiana de bicicletas, repuestos y accesorios. Propone un agente n8n con grounding y reglas deterministas, Telegram para clientes y Streamlit como CRM administrativo.

## Estado actual

El repositorio contiene la especificacion, arquitectura, tareas, matriz de trazabilidad, contexto academico, diccionario de datos, skills, bootstrap local de uv, validadores SDD y dependencias fijadas. El bundle original de AdventureWorks ya se descargo a `data/raw/` (ignorado por Git) y sus hashes se verificaron.

**Todavia no contiene una implementacion funcional de PymePilot.** AdventureWorks aun no se ha transformado/importado; tampoco se han creado workflows ni ejecutado una app Streamlit. Docker/Compose y credenciales OpenRouter, Google Sheets y Telegram faltan en el entorno actual. Los documentos de SDD registran esos bloqueos; no se reporta como completado nada probado solo con fixtures o documentacion.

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
make export
make test
make type
make lint
make format-check
make sdd-check
make compose-config  # requiere Docker
```

La resolucion, sincronizacion de dependencias y export runtime a `app/requirements.txt` ya se comprobaron con Python 3.14.4. La app, los servicios y las integraciones siguen pendientes. Antes de Compose, copia `.env.example` a `.env` y define el password local de PostgreSQL y la clave de cifrado n8n. `.env` esta ignorado por Git. No crear una hoja ni importar datos reales hasta tener autorizacion del propietario. El servicio Streamlit usa el profile `app` cuando exista `app/app.py`.

## Licencia y datos

El codigo de este proyecto se ofrece bajo MIT. AdventureWorks conserva su atribucion/licencia y su naturaleza de datos historicos. Los datos complementarios sinteticos se identifican en su campo `source` y en las vistas.
