# Guía de configuración de APIs y credenciales por integrante

Cada integrante del equipo debe configurar **sus propias credenciales locales** en su archivo `.env` (ignorado por Git) y en su instancia local de n8n. **Nunca** compartas llaves reales por Git, fixtures, capturas o JSONs exportados.

---

## 1. Regla de aislamiento por persona

* **Archivo `.env` individual:** cada máquina genera sus propios secretos internos y guarda sus propias APIs (`OPENROUTER_API_KEY`, `GOOGLE_SHEETS_SPREADSHEET_ID`, `TELEGRAM_BOT_TOKEN`).
* **Cuentas de prueba propias:** cada integrante usa su propia API key gratuita de OpenRouter, su propio proyecto OAuth + hoja `PymePilot_Sandbox` en Google Drive y su propio bot de prueba en Telegram.
* **Workflows limpios en Git:** cualquier JSON exportado en `n8n/` debe salir con `active: false` y **sin** bloques `credentials` ni IDs literales de hojas de cálculo.

---

## 2. Preparar el `.env` local

1. Crea `.env` local con secretos internos aleatorios y permisos privados:
   ```bash
   ./.tools/uv run --script scripts/setup/bootstrap_local_env.py
   ```
   El script no sobreescribe un `.env` existente. Si ya tienes uno, conserva sus valores y completa manualmente solo los secretos internos que falten. No copia credenciales externas.
2. Agrega tus propias `OPENROUTER_API_KEY`, `TELEGRAM_BOT_TOKEN` y configuración de Google cuando las tengas autorizadas, y define al menos la credencial local del administrador de Streamlit (`PYTHONPATH=. ./.tools/uv run python scripts/setup/set_admin_password.py` para `PYME_ADMIN_PASSWORD_HASH` en `.env`, o gestiona roles con `PYTHONPATH=. ./.tools/uv run python scripts/setup/manage_users.py`).
3. El modelo (`nvidia/nemotron-3.5-super-vl:free`) y la URL oficial de la TRM (`https://www.datos.gov.co/resource/32sa-8pi3.json`) ya vienen configurados directamente dentro de los workflows de n8n y servicios Python (no necesitan variables en `.env`).
4. **Ojo con `GOOGLE_SHEETS_SPREADSHEET_ID`:** pega **únicamente el ID de 44 caracteres** que aparece en la URL de tu hoja (`/spreadsheets/d/<ESTE_ID>/edit`), **no** la URL completa `https://...`.

---

## 3. Levantar Docker local y crear las tablas técnicas de PostgreSQL

`docker-compose.yml` mantiene PostgreSQL sin puerto en el host y n8n sin puerto público. Para abrir el editor de n8n únicamente en tu equipo (`127.0.0.1:5678`) sin modificar el `docker-compose.yml` versionado, usa un archivo override local **fuera del repositorio** (por ejemplo `~/.config/pymepilot/docker-compose.local.yml`):

```yaml
services:
  n8n:
    ports:
      - "127.0.0.1:5678:5678"
    environment:
      N8N_HOST: localhost
      N8N_EDITOR_BASE_URL: http://localhost:5678/
      N8N_WEBHOOK_URL: http://localhost:5678/
      N8N_SECURE_COOKIE: "false"
```

El Compose versionado pasa `GOOGLE_SHEETS_SPREADSHEET_ID`, `PYME_N8N_SERVICE_TOKEN` y `TELEGRAM_INTERNAL_TOKEN` desde `.env`, y configura `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` para que los nodos controlados lean esos valores. El override local solo añade el acceso loopback al editor y ajusta sus URLs.

Levanta `postgres` y `n8n` y aplica el esquema técnico idempotente:

```bash
docker compose -f docker-compose.yml -f ~/.config/pymepilot/docker-compose.local.yml up -d --wait postgres n8n
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U pymepilot -d pymepilot -f - < n8n/postgres/001_technical_state.sql
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U pymepilot -d pymepilot -f - < n8n/postgres/002_write_intents.sql
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U pymepilot -d pymepilot -f - < n8n/postgres/003_trm_cache.sql
docker compose exec -T postgres psql -v ON_ERROR_STOP=1 -U pymepilot -d pymepilot -f - < n8n/postgres/004_customer_registration.sql
```

* **Si usas GitHub Codespaces:** abre el editor con la URL HTTPS de la pestaña `PORTS` (puerto `5678`) y ten presente que la URI de redirección OAuth de Google cambia a `https://<TU-CODESPACE>-5678.<DOMINIO-CODESPACES>/rest/oauth2-credential/callback` (puerto `5678` temporalmente en `Public` durante el flujo OAuth).

---

## 4. Configurar OpenRouter API

1. Obtén una clave gratuita en [OpenRouter Keys](https://openrouter.ai/keys) y guárdala en `OPENROUTER_API_KEY=` dentro de tu `.env` local.
2. En n8n (`http://localhost:5678/home/credentials`) → **Add credential → `OpenRouter API`** → pega tu clave y guarda.
3. Verifica en cada nodo de modelo (`OpenRouter Chat Model Admin` y `OpenRouter Público (T=0)`) que el modelo sea `nvidia/nemotron-3.5-super-vl:free` con **`Temperature = 0`**.

---

## 5. Configurar Google Cloud Console, Google Sheets OAuth2 y la hoja Sandbox

### 5.1 Google Cloud Console
1. Crea o selecciona un proyecto en [Google Cloud Console](https://console.cloud.google.com/) (ej. `PymePilot-Dev`).
2. Ve a **APIs y servicios → Biblioteca** y habilita **ambas** APIs:
   * **Google Sheets API**
   * **Google Drive API** *(requerida para listar hojas por nombre)*.
3. Ve a **Google Auth Platform**:
   * **Información de la marca:** registra nombre de app (ej. `n8n PymePilot`) y tus correos.
   * **Público:** selecciona **Externo** y en **Usuarios de prueba (`Add test users`)** agrega **tu propio correo de Google** *(sin esto aparece `Error 403: access_denied`)*.
   * **Acceso a los datos:** incluye los permisos de Google Sheets y Google Drive.
4. Ve a **Clientes → Crear cliente → Aplicación web**:
   * En **URIs de redireccionamiento autorizados (`+ Agregar URI`)**, pega exactamente:
     ```text
     http://localhost:5678/rest/oauth2-credential/callback
     ```
     *(No abras esa URL directamente en el navegador; Google la llama automáticamente con `?code=...&state=...`).*
   * Copia el **Client ID** y **Client Secret**.

### 5.2 Credencial en n8n (error frecuente)
1. En `http://localhost:5678/home/credentials` → **Add credential** → elige exactamente **`Google Sheets OAuth2 API`** *(**no** uses `Google Drive OAuth2 API` ni `Service Account`)*.
2. Pega tu **Client ID** y **Client Secret**.
3. **No pulses `Save` todavía:** primero haz clic en **`Sign in with Google`**, autoriza con tu cuenta *test user*, espera el banner verde **`Account connected`** y recién entonces pulsa **`Save`**.

### 5.3 Formato y carga inicial de la hoja de cálculo en Google Sheets
1. Crea una hoja de pruebas (ej. `PymePilot_Sandbox`) y copia su ID en `GOOGLE_SHEETS_SPREADSHEET_ID=` en `.env` (luego recrea el contenedor `n8n` con `up -d --wait n8n`).
2. En **Archivo → Configuración**:
   * **Configuración regional:** `Estados Unidos` *(mantiene `.` como separador decimal para `Decimal` y JSON)*.
   * **Zona horaria:** `(GMT-05:00) Bogotá`.
3. Genera localmente los 12 CSVs ya formateados y validados (y, si necesitas un plan reproducible `--dry-run` o exportar por separado las filas `synthetic_demo`, usa `scripts/etl/import_sheets.py --dry-run --dataset all` y `scripts/seed/export_synthetic_demo.py`):
   ```bash
   ./.tools/uv run python scripts/etl/format_sheets.py
   ```
4. Importa cada `.csv` de `data/processed/sheets/` en Google Sheets mediante **Archivo → Importar → Subir**:
   * **Ubicación de importación:** **`Insertar hoja(s) nueva(s)`** *(o `Reemplazar la hoja actual` si ya creaste la pestaña con ese nombre)*.
   * **Tipo de separador:** `Detectar automáticamente`.
   * **Desmarca** *"Convertir texto en números, fechas y fórmulas"* para no alterar IDs, fechas ISO ni strings decimales.
   * Al final elimina la `Hoja 1` vacía y confirma las **12 pestañas exactas**: `Products`, `Suppliers`, `SupplierOffers`, `Inventory`, `Customers`, `Quotes`, `QuoteDetails`, `Orders`, `OrderDetails`, `OrderStatusHistory`, `CommercialPolicies` y `Audit`.

---

## 6. Credencial de PostgreSQL en n8n

En `http://localhost:5678/home/credentials` → **Add credential → `Postgres`**:
* **Host:** `postgres`
* **Port:** `5432`
* **Database:** `pymepilot` *(o tu `POSTGRES_DB`)*
* **User:** `pymepilot` *(o tu `POSTGRES_USER`)*
* **Password:** el valor de `POSTGRES_PASSWORD` de tu `.env` local.

---

## 7. Configurar Bot de Telegram (modo privado sin puertos públicos)

1. En Telegram abre **`@BotFather`** (verificado) y envía `/newbot`. Asigna nombre y username terminado en `bot`.
2. Envía `/setjoingroups` → selecciona tu bot → **`Disable`** *(limita el MVP a chats privados)*.
3. *(Opcional)* Envía `/setcommands` y registra `/start`, `/nuevo`, `/cotizaciones`, `/pedidos`, `/estado`, `/ayuda`.
4. Guarda el token en `TELEGRAM_BOT_TOKEN=` en tu `.env` local.
5. En n8n (`http://localhost:5678/home/credentials`) → **Add credential → `Telegram API`** → pega tu **Access Token** y pulsa **`Save`**.

---

## 8. Importar, enlazar y publicar workflows en n8n

1. Importa en este orden:
   1. `n8n/workflows/sheets-writer.json`
   2. `n8n/workflow.json`
   3. `n8n/workflows/admin-crm-read.json`
   4. `n8n/workflows/telegram-customer.json`
2. Asigna en cada nodo tus credenciales locales (`OpenRouter`, `Google Sheets OAuth2 API`, `Postgres`, `Telegram API`).
3. En **`Invocar Escritor Serializado`** (`workflow.json`), **`Invocar Escritor Comercial`** e **`Invocar Escritor Registro`** (`telegram-customer.json`), selecciona **`PymePilot - Escritor Serializado Google Sheets (v1)`**.
4. En `PymePilot - Ingreso Cliente Telegram Privado (v1)`, `PymePilot - Escritor Serializado Google Sheets (v1)` y `PymePilot - Admin CRM Read (v1)`, confirma en **`•••` (junto al título) → Settings** que **Save successful/failed production executions** estén en **`Do not save`** (`none`).
5. Pulsa **`Save`** y **`Publish`** en cada workflow.
6. Para levantar también Streamlit (`--profile app`) y el poller privado de Telegram (`--profile telegram`):
   ```bash
   docker compose -f docker-compose.yml -f ~/.config/pymepilot/docker-compose.local.yml --profile app --profile telegram up -d --wait
   ```

---

## 9. Apagar y volver a iniciar sin perder configuración

* Tus credenciales, workflows publicados y cuenta local de n8n viven en el volumen Docker **`n8n_data`**, y las tablas técnicas viven en **`postgres_data`**.
* Al apagar tu computador normalmente (o si pausas con `docker compose ... stop`), **no pierdes nada**.
* **Nunca ejecutes `docker compose down -v`**: el flag `-v` borra los volúmenes y te dejaría n8n de fábrica.
* Si al reiniciar el equipo los contenedores no arrancaron solos, solo ejecuta de nuevo:
  ```bash
  docker compose -f docker-compose.yml -f ~/.config/pymepilot/docker-compose.local.yml up -d --wait postgres n8n
  ```
