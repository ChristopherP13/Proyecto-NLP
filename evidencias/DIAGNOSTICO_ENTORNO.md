# Evidencia de inspeccion del entorno

Fecha: 2026-11-26

## Workspace

- Directorio: `/home/chris/Desktop/Project_PLN`.
- `pwd` y listado inicial confirmaron solo `.omo/`; no habia codigo de producto que preservar.
- `git status --short --branch` devolvio `fatal: not a git repository`; Git instalado, repositorio aun no inicializado.

## Plataforma y recursos observados

- Linux x86_64, kernel `7.0.0-44-generic`.
- CPU: 4 cores (`getconf _NPROCESSORS_ONLN`).
- Memoria: 11 GiB total, 7.0 GiB disponibles (`free -h`).
- Disco del filesystem: 77 GiB total, 43 GiB disponibles (`df -h .`).
- Git 2.53.0, Python 3.14.4, Node v26.13.1, npm 11.20.1, Bun 1.4.5, GNU Make 4.4.1 y GitHub CLI 2.46.0 disponibles.
- Google Chrome 158 y LibreOffice 26.2.7.3 disponibles; Chromium no instalado.

## Herramientas ausentes al iniciar

- Docker, Docker Compose, Podman, `uv`, pytest y los paquetes Streamlit, Pydantic, Plotly, FPDF2, pypdf, DuckDB y Polars no estaban disponibles en el entorno global.
- `pdflatex`, XeLaTeX, Tectonic y Typst no estaban disponibles. `pdftoppm` y `pdftotext` existen; su invocacion de version no es compatible con el flag `--version`, por lo que la version no se afirma.
- El daemon LSP no alcanzo el socket `/home/chris/.omo/lsp-daemon/v0.1.0/daemon.sock`; las comprobaciones LSP de Markdown/Python no pueden reportarse como limpias.

## Consecuencia

La ausencia del CLI Docker impidio probar Compose en esta maquina. No se intentaron compras, publicaciones, permisos publicos, escrituras de Google Sheets ni configuracion de webhook. Las validaciones que requieran esos servicios se registran como bloqueadas hasta ejecutarlas en un entorno autorizado.
