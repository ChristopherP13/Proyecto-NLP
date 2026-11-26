# Verificacion de versiones y metadatos de distribucion

Fecha de consulta: 2026-11-26. Solo se consultaron metadatos publicos; no se descargaron ni ejecutaron contenedores ni paquetes.

| Componente | Resultado observado | Fuente |
|---|---|---|
| n8n | Release `2.47.3` existe. Docker Hub publica tag `n8nio/n8n:2.47.3`; manifest index digest `sha256:6723b440354bb8e1395a1ecee12685fe03923f897bf6e4d5bb2c6c2bd2051697`; amd64 image digest `sha256:ded8d75c4e511eefa824daf3d49a2c719037c98649d41783f2ee4f40deacf5fd`. | https://github.com/n8n-io/n8n/releases/tag/n8n%402.47.3 y https://hub.docker.com/v2/repositories/n8nio/n8n/tags/2.47.3 |
| PostgreSQL | Tag `17.7-alpine` activo. Manifest index digest `sha256:bb377b7239d2774ac8cc76f481596ce96c5a6b5e9d141f6d0a0ee371a6e7c0f2`; amd64 image digest `sha256:a6d31f853205ce20d399df4e33a0b4c715672f232f4ee7440499747e6e02c126`. | https://hub.docker.com/v2/repositories/library/postgres/tags/17.7-alpine |
| Python HTTP client | PyPI muestra `httpx2 2.16.2`, `Requires-Python >=3.11`, extras `http2`, `brotli`, `zstd`; el runtime 3.14 satisface el requisito publicado. | https://pypi.org/pypi/httpx2/json |
| Streamlit | `1.67.0` publicado con `Requires-Python >=3.11` y classifiers que incluyen Python 3.14. | https://pypi.org/pypi/streamlit/1.67.0/json |
| fpdf2 | Documentacion oficial consultada indica version `2.9.0` y Python 3.10+; no se hallo una matriz que declare probado Python 3.14. La compatibilidad se confirmara al instalar y ejecutar. | https://py-pdf.github.io/fpdf2/ y https://github.com/py-pdf/fpdf2/releases/tag/2.9.0 |

Estas consultas no prueban que las imagenes arranquen ni que las dependencias resuelvan en esta maquina. Compose y la instalacion se verifican por separado cuando el runtime esta disponible.
