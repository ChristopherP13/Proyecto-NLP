# Verificación de runtime local

Fecha: 2026-11-27

## Docker Compose

- `scripts/setup/bootstrap_local_env.py` creó `.env` solo porque no existía. Generó secretos internos aleatorios con permisos privados; no se mostraron ni se versionan. Las credenciales OpenRouter, Google Sheets y Telegram permanecen vacías.
- `docker compose config --quiet`: salida 0.
- `docker compose build`: imagen `project_pln-workspace` construida con Python `3.14.2`, uv `0.13.10` y las dependencias runtime fijadas. Se descargaron las imágenes fijadas de n8n y PostgreSQL.
- `docker compose up -d --wait`: salida 0. PostgreSQL y n8n quedaron saludables; `workspace` quedó ejecutándose. `docker compose ps` muestra únicamente puertos internos de contenedor, sin mapeos al host.
- Desde `workspace`, `socket.create_connection(("n8n", 5678))` resolvió el DNS del servicio y estableció conexión TCP.
- n8n recibió los tokens internos desde `.env`; solo se comprobó su presencia booleana. `GOOGLE_SHEETS_SPREADSHEET_ID` sigue vacío. `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` habilita el acceso de nodos controlados a las variables `$env` requeridas.

## PostgreSQL y n8n

- `docker compose exec -T n8n n8n --version`: `2.47.3`.
- Se aplicaron `n8n/postgres/001_technical_state.sql` y la migración aditiva `002_write_intents.sql` en PostgreSQL local. Las tablas y funciones técnicas existen; `writer_lease` conserva una fila.
- Una transacción insertó dos veces el mismo `(bot_id, update_id)`. La segunda inserción produjo `unique_violation`; la transacción terminó en `ROLLBACK`. Después de la prueba, `telegram_updates`, `pending_proposals` y `operations` conservaron cero filas.
- `tests/verification/write_intents.sql` terminó en `ROLLBACK` tras probar binding de preview/propuesta, deduplicación, leases, fencing, conciliación y consumo tras éxito verificado.
- Los cuatro workflows se importaron en n8n `2.47.3`: Admin Chat/CRM API, Admin CRM Read, Escritor Serializado Sheets e Ingreso Privado Telegram. Sus JSON mantienen IDs estables y las reimportaciones actualizaron los nodos modificados.
- Durante la verificación se crearon dos duplicados locales antes de fijar IDs estables. Se comprobó que estaban inactivos y sin ejecuciones, publicaciones ni webhooks; se eliminaron únicamente esos dos registros de prueba. Luego se importó el workflow CRM Read con ID estable; todos permanecen `active=false`.
- `node --test` ejecutado dentro del contenedor n8n: 85 pruebas de los Code nodes admin, poller, CRM read, writer y motor comercial pasaron. Ejecutan el código de los JSON con contextos controlados; no activan workflows ni hacen llamadas a Google.
- No se activó ningún workflow. Sin credenciales OpenRouter, Google y Telegram, no se ejecutaron llamadas de agente, Sheets ni Bot API.
- El profile `app` no se inició porque todavía no existe `app/app.py`.

## TRM pública

- `./.tools/uv run --script scripts/verification/check_trm.py --date 2026-11-27`: GET real de solo lectura, HTTP 200; respuesta `3630.89 COP`, intervalo `2026-11-26` a `2026-11-27`. El resultado validado está en `evidencias/trm-muestra-2026-11-27.json`.
- Las URLs TRM de los workflows filtran ambas fechas de vigencia por la fecha `America/Bogota` y limitan a un registro. Los workflows permanecen inactivos, por lo que no se ha probado una ejecución HTTP n8n.

## Contratos CRM y nodos de workflow

- El workflow `PymePilot - Admin CRM Read (v1)` se importó en n8n con su ID estable y permanece inactivo. Su API devuelve datos de Sheets solo tras credenciales OAuth2 y el token interno; sin esa credencial, no se probó un read real.
- Los tests de código de auth, cálculo, CRM read y writer ejecutados en Node dentro de n8n suman 85 pasadas; ejecutan snippets exportados con contextos de prueba, no webhooks activos.
- El cliente Python tipado para `admin/read` y `admin/chat` pasa cuatro pruebas de contrato y error con `httpx2.MockTransport`; no sustituye el POST real a un webhook activo.

## Límites de esta evidencia

Esto demuestra arranque local, salud, importación y DNS interno; no demuestra respuestas HTTP de producción, una llamada real al LLM, acceso real a Sheets ni Telegram. El Dev Container aún no se abrió desde VS Code.
