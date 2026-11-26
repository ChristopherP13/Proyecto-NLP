# Bootstrap local y puerta SDD

Fecha: 2026-11-26

## uv

- Fuente: release oficial Astral uv `0.13.10`, artefacto `uv-x86_64-unknown-linux-gnu.tar.gz`.
- Fuentes: [release](https://github.com/astral-sh/uv/releases/tag/0.13.10) y [checksum oficial](https://releases.astral.sh/github/uv/releases/download/0.13.10/uv-x86_64-unknown-linux-gnu.tar.gz.sha256).
- SHA-256 fijado: `bf65ac1a0af10f92c522d91ac096c7c0a39657647b155577e7836c2cbbb4526c`.
- Comando: `bash scripts/setup/bootstrap_uv.sh`.
- Resultado: `uv-x86_64-unknown-linux-gnu.tar.gz: OK`; instalado en `.tools/uv`; version observada: `uv 0.13.10 (x86_64-unknown-linux-gnu)`.
- La primera ejecucion verifico el checksum pero la comprobacion de version esperaba una salida sin arquitectura. Se ajusto al formato observado y la segunda ejecucion instalo el binario. No se cambio PATH ni configuracion global.

## Validadores y pruebas

- `./.tools/uv run --script scripts/verification/validate_sdd.py --root .`: pasa.
- `./.tools/uv run --script scripts/verification/validate_traceability.py --root .`: pasa.
- `UV_CACHE_DIR=.uv-cache ./.tools/uv run --with pytest pytest tests/verification/test_sdd_validators.py -q`: `2 passed`.
- Las dos pruebas se probaron contra mutaciones de su dueño: omitir `SPEC.md` de los artefactos requeridos y desactivar la deteccion de IDs duplicados. Cada prueba fallo por la asercion esperada; al restaurar el codigo, la suite paso de nuevo.
- Ruff check: `All checks passed!`; Ruff format: `3 files already formatted`.
- basedpyright: `0 errors, 0 warnings, 0 notes`.
- `bash -n scripts/setup/bootstrap_uv.sh`: sin errores.

## Limites de esta evidencia

- `gitleaks` no esta instalado. Los archivos nuevos se revisaron manualmente; no se encontro ningun token, credencial o dato personal. No se afirma un escaneo automatizado.
- `lsp_diagnostics` no pudo conectar con el daemon en `/home/chris/.omo/lsp-daemon/v0.1.0/daemon.sock`; basedpyright cubrio el chequeo de tipos local.
- Estas verificaciones solo prueban bootstrap y estructura documental. No existen aun manifests de la app, servicios, workflows ni integraciones funcionales.
