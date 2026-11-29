# Evidencia TG-01: Poller privado saliente de Telegram (`scripts/telegram/poller.py`)

Fecha: 2026-11-29  
Componentes verificados offline:
- [poller.py](file:///home/johan/Proyecto-NLP/scripts/telegram/poller.py)
- [docker-compose.yml](file:///home/johan/Proyecto-NLP/docker-compose.yml) (servicio opcional `telegram-poller` bajo `--profile telegram`)
- [test_telegram_poller.py](file:///home/johan/Proyecto-NLP/tests/unit/test_telegram_poller.py)

## 1. Controles verificados con `MockTransport` y pruebas unitarias (`13 passed`)

1. **Preflight y exclusividad con webhook:** `getMe` resuelve `bot_id`; `getWebhookInfo` falla en cerrado (`ActiveWebhookError`) si hay webhook activo, salvo que se autorice `--delete-webhook` (`drop_pending_updates=false`).
2. **Despacho ordenado y avance durable de cursor:** los updates se ordenan por `update_id`, se reenvían a `POST http://n8n:5678/webhook/v1/internal/telegram/update` con `X-Telegram-Internal-Token`, y solo se persiste `offset = update_id + 1` tras aceptación (`200`) o rechazo permanente (`403 PRIVATE_CHAT_ONLY`).
3. **Resiliencia y reanudación tras caída:** ante `503` o falla en el update N, detiene el lote y conserva `offset` antes de ese update; un nuevo `TelegramPoller` retoma desde el archivo de cursor persistido (`0o600`).
4. **Redacción y aislamiento:** bloquea URLs públicas (`app.github.dev`, hosts externos), redacta `bot<id>:<token>` en errores/diagnósticos y aplica bloqueo `flock` de instancia única.
5. **Compose schema:** `docker compose --profile app --profile telegram config -q` validado con código `0` (sin puertos publicados ni acceso a `database`).

## 2. Pasos manuales requeridos para prueba controlada en vivo (`TG-01` / `TG-02` / `INT-02`)

La prueba real contra Telegram Bot API no se ejecutó automáticamente en esta sesión:
1. Reimportar la versión más reciente de [telegram-customer.json](file:///home/johan/Proyecto-NLP/n8n/workflows/telegram-customer.json) en n8n (`2.47.3`), reenlazar sus credenciales locales de PostgreSQL/OpenRouter/Telegram/Google Sheets y mantenerlo publicado.
2. Verificar `.env` local con `TELEGRAM_BOT_TOKEN` y `TELEGRAM_INTERNAL_TOKEN`.
3. Ejecutar comprobación previa sin iniciar consumo continuo:
   `docker compose --profile telegram run --rm telegram-poller uv run --locked --no-sync python scripts/telegram/poller.py --check-only`
4. Iniciar el sidecar privado:
   `docker compose --profile app --profile telegram up -d telegram-poller`
5. Desde un chat privado con el bot de pruebas, validar `/start`, `/nuevo`, consulta de catálogo y los botones separados `quote` -> `order`.
