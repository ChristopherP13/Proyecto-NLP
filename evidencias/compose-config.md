# Configuracion Compose y Dev Container

Fecha: 2026-11-27

## Imagenes fijadas

`evidencias/dependency-version-check.md` registra los digest de indice y amd64 verificados para Python `3.14.2-slim-bookworm`, uv `0.13.10`, n8n `2.47.3` y PostgreSQL `17.7-alpine`. En esta sesion se construyo la imagen del workspace y se descargaron las dos imagenes de servicios fijadas.

## Verificacion estatica

- `python3 -m json.tool .devcontainer/devcontainer.json`: JSON valido.
- `./.tools/uv run --no-project --with pyyaml python -c 'import yaml; from pathlib import Path; config = yaml.safe_load(Path("docker-compose.yml").read_text()); services = config["services"]; assert "ports" not in services["postgres"]; assert "ports" not in services["n8n"]; assert config["networks"]["database"]["internal"] is True; assert services["streamlit"]["profiles"] == ["app"]; print("Compose YAML parses; database has no host port; database network is internal; Streamlit is profile-gated.")'`: YAML parsea y las aserciones estructurales pasan.
- PostgreSQL solo esta conectado a `database` (`internal: true`). n8n se conecta a `database` y `egress`; workspace/Streamlit solo a `egress`. Ningun servicio tiene un mapeo host `ports`.
- Dev Container declara los puertos `5678` y `8501` como `private`. Su conjunto de servicios no inicia Streamlit. El profile `app` queda deshabilitado mientras no exista `app/app.py`.
- `.dockerignore` excluye `.env*`, `.tools`, `.venv`, caches y datos descargados del contexto de build.

## Verificacion con Docker real

- Docker Engine `29.10.1`, Compose `5.8.0` y Buildx `0.39.1` estan disponibles en el host.
- `docker compose config --quiet`: salida 0.
- `docker compose build`: construccion correcta de `project_pln-workspace` con Python `3.14.2` y uv fijado.
- `docker compose up -d --wait`: PostgreSQL y n8n saludables; `workspace` ejecutandose.
- `docker compose ps` confirma que no hay puertos publicados al host. PostgreSQL pertenece a la red `database` interna; Streamlit permanece bajo el profile `app`.
- Desde `workspace` se resolvio `n8n` y se conecto al puerto interno `5678`.
- n8n recibe los tokens internos desde `.env`; solo se comprobo su presencia, nunca se imprimieron. El ID de la hoja sigue vacio.
- `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` esta definido en el servicio para permitir a los nodos controlados leer las variables `$env` requeridas.
- La aplicacion de esquema, persistencia e importacion n8n se registra en `evidencias/runtime-verification.md`.

## Verificación en VS Code Dev Container (2026-11-29)

- Abierto en VS Code mediante `.devcontainer/devcontainer.json` sobre el servicio `workspace` (montando `.:/workspace`, `poppler-utils` en `Dockerfile`, y cachés en `/tmp/uv-cache`, `/tmp/ruff_cache` y `/tmp/pytest_cache`):
  - `pwd` -> `/workspace`
  - `whoami` -> `app`
  - `uv run pytest -q` -> `139 passed, 6 skipped in 13.10s` (las 6 pruebas de integración PostgreSQL se omiten por diseño porque `workspace` opera solo en la red `egress`).
  - `getent hosts postgres n8n` -> resuelve únicamente `n8n` (`172.18.0.3 n8n`), confirmando el aislamiento de `postgres` dentro de la red interna `database`.
