# Estado del bootstrap de aplicacion

Fecha: 2026-11-26

## Completado localmente

- `ENV-01`: Python `3.14.4`, uv `0.13.10`, `uv.lock` reproducible, entorno sincronizado y `app/requirements.txt` exportado sin dependencias dev. Detalle en `evidencias/dependencies-and-secrets.md`.
- `make ci`: Ruff, formato, basedpyright, pytest (8 pruebas) y ambos validadores SDD pasan.
- `INFRA-01`: Dockerfile y Compose usan digests oficiales; PostgreSQL no publica puertos y solo se conecta a la red interna; Dev Container configura forwarding privado. JSON y YAML pasan parseo local. Streamlit permanece en profile `app` hasta que exista `app/app.py`.

## Bloqueado por Docker

- `make compose-config` termina con error 127: `make: docker: No such file or directory`.
- No se ejecutaron Docker build, `docker compose up`, healthchecks, PostgreSQL real ni forwarding real. `INFRA-01` sigue pendiente de esas pruebas; el parseo estatico no sustituye `docker compose config`.
- Antes de Compose, el operador debe copiar `.env.example` a `.env` y asignar `POSTGRES_PASSWORD` y `N8N_ENCRYPTION_KEY`. No se versionan credenciales.

## Herramientas de seguridad ausentes

`gitleaks` no esta instalado. Los ejemplos de entorno se revisaron manualmente y dejan secretos vacios; no se afirma un escaneo automatizado.
