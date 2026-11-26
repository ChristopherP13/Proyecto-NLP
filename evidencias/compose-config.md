# Configuracion Compose y Dev Container

Fecha: 2026-11-26

## Imagenes fijadas

`evidencias/dependency-version-check.md` registra los digest de indice y amd64 verificados para Python `3.14.2-slim-bookworm`, uv `0.13.10`, n8n `2.47.3` y PostgreSQL `17.7-alpine`. La metadata procede de registros/documentacion oficiales; no se descargaron ni ejecutaron imagenes.

## Verificacion estatica

- `python3 -m json.tool .devcontainer/devcontainer.json`: JSON valido.
- `./.tools/uv run --no-project --with pyyaml python -c 'import yaml; from pathlib import Path; config = yaml.safe_load(Path("docker-compose.yml").read_text()); services = config["services"]; assert "ports" not in services["postgres"]; assert "ports" not in services["n8n"]; assert config["networks"]["database"]["internal"] is True; assert services["streamlit"]["profiles"] == ["app"]; print("Compose YAML parses; database has no host port; database network is internal; Streamlit is profile-gated.")'`: YAML parsea y las aserciones estructurales pasan.
- PostgreSQL solo esta conectado a `database` (`internal: true`). n8n se conecta a `database` y `egress`; workspace/Streamlit solo a `egress`. Ningun servicio tiene un mapeo host `ports`.
- Dev Container declara los puertos `5678` y `8501` como `private`. Su conjunto de servicios no inicia Streamlit. El profile `app` queda deshabilitado mientras no exista `app/app.py`.
- `.dockerignore` excluye `.env*`, `.tools`, `.venv`, caches y datos descargados del contexto de build.

## Bloqueo de ejecucion

`docker --version` y `docker compose version` devolvieron `docker: command not found`; `make compose-config` termino con error 127 porque no existe el ejecutable. No se pudo obtener salida de `docker compose config`, ni ejecutar Docker build, arranque, healthchecks o forwarding real. El compose requiere `POSTGRES_PASSWORD` y `N8N_ENCRYPTION_KEY` en `.env`, que no se versionan. Los parseos estaticos no se cuentan como validacion Compose ni integracion.
