# Verificacion de versiones y metadatos de distribucion

Fecha de consulta: 2026-11-26. Solo se consultaron metadatos publicos; no se descargaron ni ejecutaron contenedores ni paquetes.

| Componente | Resultado observado | Fuente |
|---|---|---|
| Python runtime | Tag `python:3.14.2-slim-bookworm`; manifest index digest `sha256:e87711ef5c86aaeaa7031718a69db79d334d94c545c709583f651b8185870941`; amd64 image digest `sha256:34bb71a7de6dbecc839d8d6f8aaff8c4bf67ce01634764eaf929cb64d3ae315e`. | https://hub.docker.com/v2/repositories/library/python/tags/3.14.2-slim-bookworm y https://registry-1.docker.io/v2/library/python/manifests/3.14.2-slim-bookworm |
| uv build image | `ghcr.io/astral-sh/uv:0.13.10`; manifest index digest `sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f`; amd64 image digest `sha256:e6f7bcfb74272969c1540d61db9dca207e65d348554ffd7bf4398495d88f8c9f`. Astral documenta copiar `/uv` y `/uvx` desde esta imagen. | https://docs.astral.sh/uv/guides/integration/docker/ y https://ghcr.io/v2/astral-sh/uv/manifests/0.13.10 |
| n8n | Release `2.47.3` existe. Docker Hub publica tag `n8nio/n8n:2.47.3`; manifest index digest `sha256:6723b440354bb8e1395a1ecee12685fe03923f897bf6e4d5bb2c6c2bd2051697`; amd64 image digest `sha256:ded8d75c4e511eefa824daf3d49a2c719037c98649d41783f2ee4f40deacf5fd`. | https://github.com/n8n-io/n8n/releases/tag/n8n%402.47.3 y https://hub.docker.com/v2/repositories/n8nio/n8n/tags/2.47.3 |
| PostgreSQL | Tag `17.7-alpine` activo. Manifest index digest `sha256:bb377b7239d2774ac8cc76f481596ce96c5a6b5e9d141f6d0a0ee371a6e7c0f2`; amd64 image digest `sha256:a6d31f853205ce20d399df4e33a0b4c715672f232f4ee7440499747e6e02c126`. | https://hub.docker.com/v2/repositories/library/postgres/tags/17.7-alpine |
| Python HTTP client | PyPI muestra `httpx2 2.16.2`, `Requires-Python >=3.11`, extras `http2`, `brotli`, `zstd`; el runtime 3.14 satisface el requisito publicado. | https://pypi.org/pypi/httpx2/json |
| Streamlit | `1.67.0` publicado con `Requires-Python >=3.11` y classifiers que incluyen Python 3.14. | https://pypi.org/pypi/streamlit/1.67.0/json |
| fpdf2 | Documentacion oficial consultada indica version `2.9.0` y Python 3.10+; no se hallo una matriz que declare probado Python 3.14. La compatibilidad se confirmara al instalar y ejecutar. | https://py-pdf.github.io/fpdf2/ y https://github.com/py-pdf/fpdf2/releases/tag/2.9.0 |

Estas consultas de manifiestos no descargaron ni ejecutaron imagenes. Las dependencias Python se resolvieron/sincronizaron por separado en el host; Compose sigue sin validarse porque Docker no esta instalado.
