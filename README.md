# PymePilot AI

Proyecto academico de PLN para una distribuidora colombiana de bicicletas, repuestos y accesorios. Propone un agente n8n con grounding y reglas deterministas, Telegram para clientes y Streamlit como CRM administrativo.

## Avance publicado en este commit

Este primer avance contiene la especificacion del producto, arquitectura, tareas, matriz de trazabilidad, contexto academico, diccionario de datos, reglas de agentes y skills reutilizables. Tambien registra el diagnostico del entorno y verificaciones publicas de TRM, OpenRouter y versiones de imagenes.

**Todavia no contiene una implementacion funcional.** No se han descargado/importado datos AdventureWorks, creado workflows de PymePilot, ejecutado la app ni realizado pruebas de integracion. Docker/Compose y credenciales OpenRouter, Google Sheets y Telegram faltan en el entorno actual. Los documentos de SDD registran esos bloqueos; no se reporta como completado nada probado solo con fixtures o documentacion.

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
- `skills/`: seis procedimientos reutilizables de PymePilot.
- `evidencias/`: diagnostico y consultas publicas verificadas.

## Entorno de desarrollo

El proyecto fija dependencias Python con `uv` y servicios con Docker Compose. Cuando esten implementados, los comandos previstos son:

```bash
uv sync --all-groups
uv run pytest
uv run basedpyright
uv run ruff check .
uv run ruff format --check .
docker compose config
```

Las credenciales se configuran manualmente en n8n y/o secretos locales ignorados por Git. No crear una hoja ni importar datos reales hasta tener autorizacion del propietario.

## Licencia y datos

El codigo de este proyecto se ofrece bajo MIT. AdventureWorks conserva su atribucion/licencia y su naturaleza de datos historicos. Los datos complementarios sinteticos se identifican en su campo `source` y en las vistas.
