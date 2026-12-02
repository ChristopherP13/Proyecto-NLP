# CLI local de restablecimiento del administrador

Fecha: 2026-12-02. Se añadió `reset-admin` a `scripts/setup/manage_users.py`. El comando solicita dos veces la nueva contraseña con `getpass`, la valida en memoria y delega al `UserStore.update_user()` existente, que almacena solo el verificador scrypt en el almacén local con escritura atómica y permisos `0600`. No acepta contraseñas como argumentos, variables de entorno ni entrada canalizada, y no imprime ni devuelve el password o su hash.

La regresión se probó únicamente con `PYME_USERS_FILE` apuntando a directorios temporales y verificador(es) sintéticos. Se comprobó el reemplazo del bootstrap admin por una entrada local, rechazo de administrador inactivo antes de solicitar la clave, contraseñas vacías o no coincidentes, y fallos de prompt seguro/EOF/interrupción. La prueba confirma que el valor nuevo no aparece en stdout/stderr y que el usuario anterior conserva su contraseña cuando el reset se rechaza.

Verificaciones ejecutadas en el entorno de desarrollo:

| Comando | Resultado |
|---|---|
| `UV_OFFLINE=1 ./.tools/uv run pytest tests/unit/test_manage_users.py tests/unit/test_users.py -q --tb=line` | 11 passed |
| `UV_OFFLINE=1 ./.tools/uv run basedpyright scripts/setup/manage_users.py tests/unit/test_manage_users.py` | 0 errores, 0 warnings |
| `UV_OFFLINE=1 ./.tools/uv run ruff check scripts/setup/manage_users.py tests/unit/test_manage_users.py` | Pasa |
| `UV_OFFLINE=1 ./.tools/uv run ruff format --check scripts/setup/manage_users.py tests/unit/test_manage_users.py` | Pasa |
| `UV_OFFLINE=1 ./.tools/uv run python /home/chris/.cache/opencode/packages/oh-my-openagent@5.1.83/node_modules/oh-my-openagent/dist/skills/programming/scripts/python/check-no-excuse-rules.py scripts/setup/manage_users.py tests/unit/test_manage_users.py` | Sin violaciones |
| `lsp_diagnostics` en los dos archivos | No disponible: el daemon LSP no alcanzó su socket |

La contraseña real no se recuperó y el reset **no se ejecutó**. El administrador debe ejecutar el comando en el mismo directorio, entorno y almacén `PYME_USERS_FILE` que usa Streamlit:

```bash
PYTHONPATH=. ./.tools/uv run --script scripts/setup/manage_users.py reset-admin --username admin
```

El CLI no modifica `.env` ni los hashes bootstrap allí configurados; materializa o actualiza el administrador en el almacén local. Si Streamlit corre en Compose o usa una ruta `PYME_USERS_FILE` distinta, el comando debe ejecutarse en ese mismo entorno. No se ejecutó contra Docker ni contra la cuenta real.
