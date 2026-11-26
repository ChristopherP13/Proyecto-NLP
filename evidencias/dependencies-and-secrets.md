# Dependencias Python y revision de secretos

Fecha: 2026-11-26

## Entorno reproducible

- Python local: `3.14.4`; `.python-version` declara `3.14`.
- uv local: `0.13.10` en `.tools/uv`.
- Dependencias runtime fijadas: Streamlit `1.67.0`, fpdf2 `2.9.0`, httpx2 `2.16.2` con extras HTTP/2, Brotli y Zstandard; Pydantic resuelto a `2.14.4` en `uv.lock`.
- DuckDB `2.0.1` queda en el grupo dev para el ETL SQL-shaped; no se fija Polars porque el pipeline consulta CSV directamente con DuckDB. Polars `2.2.0` fue evaluado, pero su wheel runtime de 49.7 MiB excedio el timeout de descarga de 10 minutos y era innecesario para este pipeline.
- `./.tools/uv lock`: `Resolved 64 packages`.
- `./.tools/uv sync --all-groups`: entorno `.venv` local creado; despues de retirar Polars, DuckDB/runtime/dev quedaron instalados.
- `make lock`: `Resolved 64 packages`.
- `make export`: genero `app/requirements.txt` desde el lock con `--no-dev` y hashes.

## Gates ejecutados

- `make lint`: `All checks passed!`.
- `make format-check`: `36 files already formatted`.
- `make type`: basedpyright `0 errors, 0 warnings, 0 notes`.
- `make test`: `8 passed`.
- `make sdd-check`: ambos validadores terminaron con `validation passed`.
- `make ci`: los cinco gates anteriores pasaron en una ejecucion.
- Se rompio cada dueño de prueba por separado: omitir `SPEC.md`, desactivar la deteccion de IDs duplicados, quitar la validacion de tamaño/hash y alterar la seleccion de miembros del ZIP hicieron fallar sus casos correspondientes. Se restauraron los cambios y `make ci` paso con ocho pruebas.

## Secretos y alcance

- `.env.example` y `app/.env.example` dejan vacios los valores de claves, tokens, passwords y spreadsheet ID. Los archivos nuevos de configuracion, ETL y dependencias se revisaron manualmente; no se encontro ningun secreto.
- `gitleaks` no esta instalado, asi que no se afirma un escaneo automatizado.
- No hay servicio Streamlit funcional ni se ha iniciado Docker/Compose. Estos resultados prueban el entorno local, no integraciones de aplicacion.
