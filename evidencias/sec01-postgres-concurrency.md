# Evidencia SEC-01: concurrencia y recuperación tras reinicio en PostgreSQL

- **Fecha:** 2026-11-28
- **Suite ejecutada:** `tests/integration/test_technical_state.py`
- **Comando:** `PYME_REQUIRE_PG_INTEGRATION=1 ./.tools/uv run pytest tests/integration/test_technical_state.py -v`
- **Resultado:** `4 passed in 4.66s` (0 fallos, 0 omitidas)

## Escenarios verificados contra PostgreSQL 17.7 (`proyecto-nlp-postgres-1`)

1. **`test_concurrent_telegram_update_dedupe_single_winner`:**
   - 8 hilos sincronizados con `threading.Barrier(8)` compitieron con `INSERT ... ON CONFLICT (bot_id, update_id) DO NOTHING RETURNING request_id`.
   - Exactamente 1 hilo obtuvo el reclamo (`len(winners) == 1`) y la tabla `telegram_updates` conservó 1 fila en estado `processing` (`attempts = 1`).
2. **`test_concurrent_reserve_and_lease_race`:**
   - 6 hilos sincronizados ejecutaron `reserve_customer_write(...)` en paralelo sobre la misma propuesta `quote`; todos convergieron en un único `operation_id` y 1 fila en `operations`.
   - 6 hilos compitieron en paralelo con `claim_sheet_write(op_id)`; exactamente 1 hilo obtuvo `route = "send"` con `claim_token` y los 5 restantes recibieron `status = "conflict"`.
3. **`test_expired_lease_recovery_across_postgres_restart`:**
   - Se reservó una operación `quote`, se obtuvo `claim_token`, se armó el manifiesto con `arm_sheet_write(...)` y se expiró tanto el `writer_lease` como una fila `processing` en `telegram_updates`.
   - Se ejecutó un reinicio real del contenedor (`docker compose restart postgres`) y se esperó `pg_isready`.
   - Tras el reinicio: el `claim_token` viejo fue rechazado por fencing (`finish_sheet_write(...) -> 'uncertain'`), un nuevo `claim_sheet_write(...)` enrutó a `reconcile` devolviendo el manifiesto persistido intacto, `finish_sheet_write(..., 'reconciled_succeeded')` marcó `pending_proposals.state = 'consumed'` y liberó `writer_lease`, y el registro vencido de `telegram_updates` se reclamó atómicamente (`attempts = 2`).
4. **`test_write_intents_sql_verification_passes`:**
   - Se ejecutó íntegramente `tests/verification/write_intents.sql` en el contenedor PostgreSQL real tras el reinicio sin errores de aserción.

## Estado posterior del stack Compose

- `docker compose --profile app ps`: `postgres` (`Up 31 seconds (healthy)`), `n8n` (`Up 2 hours (healthy)`), `streamlit` (`Up 18 minutes`).
- `curl -fsS http://127.0.0.1:5678/healthz` -> `{"status":"ok"}`
- `curl -fsS http://127.0.0.1:8501/_stcore/health` -> `ok`
