# Evidencia de integración en vivo (solo lectura y chat admin)

Fecha: `2026-11-28` (ejecución verificada `2026-11-29T01:56Z` / hora local `-05:00`)

## Alcance de esta verificación

Se ejecutaron llamadas reales desde el contenedor `proyecto-nlp-streamlit-1` hacia el contenedor `proyecto-nlp-n8n-1` (`n8n 2.47.3`) por DNS interno (`http://n8n:5678/webhook/v1/admin/...`), con los 4 workflows endurecidos publicados y credenciales locales ligadas únicamente en n8n.

Por política de seguridad (`AGENTS.md`), en esta sesión **no** se ejecutaron escrituras sobre Google Sheets (`/webhook/v1/admin/write`) ni pruebas manuales en Telegram Bot API.

## 1. Conectividad Compose, PostgreSQL y workflows publicados

- Contenedores activos y saludables:
  - `proyecto-nlp-n8n-1`: `127.0.0.1:5678->5678/tcp` (`healthy`)
  - `proyecto-nlp-postgres-1`: `5432/tcp` interno únicamente, sin puerto en host (`healthy`)
  - `proyecto-nlp-streamlit-1`: `127.0.0.1:8501->8501/tcp` (`healthy`, `/_stcore/health` -> `ok`)
- Los 4 workflows activos en PostgreSQL (`workflow_entity`) reportaron `active = t`, `missing_creds = 0` y `missing_subwf = 0`:
  - `sMHdSCL55LVrEGL4` (`PymePilot - Escritor Serializado Google Sheets (v1)`)
  - `a4d0c847-55e7-4875-95b1-c38be94b27ee` (`PymePilot - Admin CRM Read (v1)`)
  - `WIw9cWfTMiWYUTq6` (`PymePilot - Admin Chat y CRM API (v1)`)
  - `erwCX9hJODELKXzd` (`PymePilot - Ingreso Cliente Telegram Privado (v1)`)

## 2. Lecturas reales CRM (`admin/read`) y rechazo fail-closed (`INT-01`, `N8N-01`)

Llamadas reales mediante `N8nClient.from_environment().read(...)` (`sessionId=qa-live-read-1`, `page=1`, `pageSize=5`):

| Recurso | Estado | Total filas | Filas devueltas | Evidencia (`source / sheet / retrievedAt`) |
| :--- | :--- | ---: | ---: | :--- |
| `products` | `ok` | 260 | 5 | `business_sheet / Products / 2026-11-29T01:56:51.637Z` |
| `suppliers` | `ok` | 106 | 5 | `business_sheet / Suppliers / 2026-11-29T01:56:52.386Z` |
| `offers` | `ok` | 4 | 4 | `business_sheet / SupplierOffers / 2026-11-29T01:56:53.158Z` |
| `inventory` | `ok` | 188 | 5 | `business_sheet / Inventory / 2026-11-29T01:56:53.848Z` |
| `quotes` | `ok` | 0 | 0 | `business_sheet / Quotes / 2026-11-29T01:56:54.556Z` |
| `orders` | `ok` | 0 | 0 | `business_sheet / Orders / 2026-11-29T01:56:55.248Z` |
| `policies` | `ok` | 1 | 1 | `business_sheet / CommercialPolicies / 2026-11-29T01:56:56.001Z` |
| `audit` | `ok` | 0 | 0 | `business_sheet / Audit / 2026-11-29T01:56:56.712Z` |

- **Prueba negativa de autenticación:** petición con `X-Pyme-Token` inválido rechazada fail-closed (`code=N8N_HTTP_ERROR`, `status_code=401`, mensaje `"No autorizado"`).

## 3. Chat administrativo con OpenRouter T=0, grounding y aislamiento de sesión (`N8N-02`, `INT-02`, `AC-05`)

Llamadas reales mediante `N8nClient.from_environment().chat(...)`:

- **Turno 1 (`sessionId=qa-live-chat-a`):** consulta sobre ofertas vigentes disponibles -> `status=ok`, `requestId=REQ-mx16uzkl-o88eow2j-79e2`, `evidence_count=2`, `requiresConfirmation=False`. La respuesta citó datos verificados de `SupplierOffers` (`OFF-DEMO-001`, `AW-749`, `BK-R93R-62`, fuente `synthetic_demo`).
- **Turno 2 (`sessionId=qa-live-chat-a`):** pregunta de seguimiento sobre menor tiempo de entrega -> `status=ok`, `requestId=REQ-mx16vd0y-xlzlxvy1-1adi`. Preservó el contexto de la sesión e identificó `OFF-DEMO-003` (`AW-750`, `SUP-DEMO-01`, `2 días`, costo `120.000 COP`, fuente `synthetic_demo`).
- **Sesión aislada (`sessionId=qa-live-chat-b`):** consulta `"¿De qué producto estábamos hablando?"` -> `status=ok`, `requestId=REQ-mx16vg53-9rz7l9de-95mp`. Confirmó aislamiento declarando no tener contexto previo en esa conversación.

## 4. Pendiente fuera de alcance automatizado sin intervención externa

- **Escrituras reales en Google Sheets (`N8N-03`, `CRM-02`):** no ejecutadas en esta sesión (requieren prueba controlada en hoja sandbox / autorización explícita de escritura externa).
- **Flujo Telegram Bot API real (`TG-01`, `TG-02`):** pendiente de ejecución manual del poller/bot con usuario de prueba y validación de callbacks en chat privado.
