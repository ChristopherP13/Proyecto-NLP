BEGIN;

DO $$
DECLARE
    confirmation JSONB := '{"preview_id":"test-write-preview","actor_key":"admin:service","admin_session":"test-admin","action":"upsert_supplier","target_id":"test-supplier","target_version":1,"confirmed":true,"payload":{"nombre":"Test supplier","status":"active"}}';
    callback JSONB := '{"actor_key":"test-tg-actor","chat_key":"test-tg-chat","session_id":"tg:test-bot:test-tg-actor","requestId":"test-request"}';
    snap JSONB := '{"customer_id":"test-customer","sale_total":"500"}';
    admin_op TEXT;
    quote_op TEXT;
    order_op TEXT;
    lease UUID;
    old_lease UUID;
    quote_manifest JSONB;
    result JSONB;
BEGIN
    INSERT INTO admin_write_previews (preview_id, actor_key, admin_session, action, target_id,
        target_version, payload_hash, payload_json, expires_at, state)
    VALUES (confirmation->>'preview_id', confirmation->>'actor_key', confirmation->>'admin_session',
        confirmation->>'action', confirmation->>'target_id', 1, 'test-hash', confirmation->'payload',
        clock_timestamp() + INTERVAL '1 hour', 'pending');

    ASSERT reserve_admin_write(confirmation || '{"actor_key":"wrong"}') IS NULL, 'actor binding';
    ASSERT reserve_admin_write(confirmation || '{"admin_session":"wrong"}') IS NULL, 'session binding';
    ASSERT reserve_admin_write(confirmation || '{"action":"upsert_offer"}') IS NULL, 'action binding';
    ASSERT reserve_admin_write(confirmation || '{"target_id":"wrong"}') IS NULL, 'target binding';
    ASSERT reserve_admin_write(confirmation || '{"target_version":2}') IS NULL, 'version binding';
    ASSERT reserve_admin_write(confirmation || '{"confirmed":false}') IS NULL, 'explicit confirmation';
    ASSERT reserve_admin_write(confirmation || '{"payload":{"nombre":"Changed","status":"active"}}') IS NULL, 'snapshot binding';

    admin_op := reserve_admin_write(confirmation);
    ASSERT admin_op IS NOT NULL, 'matching preview must reserve an operation';
    ASSERT reserve_admin_write(confirmation) = admin_op, 'commit replay must return the same operation';
    ASSERT (SELECT state = 'consumed' AND operation_id = admin_op FROM admin_write_previews
            WHERE preview_id = confirmation->>'preview_id'), 'atomic preview consumption';
    UPDATE admin_write_previews SET expires_at = clock_timestamp() WHERE preview_id = confirmation->>'preview_id';
    ASSERT reserve_admin_write(confirmation) IS NULL, 'preview expiry';

    INSERT INTO sessions (session_id, channel, actor_key)
    VALUES (callback->>'session_id', 'telegram', callback->>'actor_key');
    INSERT INTO pending_proposals (proposal_id, actor_key, chat_key, session_id, version, action, expires_at,
        state, source_hash, snapshot_json, token_hash)
    VALUES ('test-quote', callback->>'actor_key', callback->>'chat_key', callback->>'session_id', 1, 'quote',
        clock_timestamp() + INTERVAL '1 hour', 'pending', 'test-source', snap, 'test-quote-token');
    ASSERT reserve_customer_write(callback || '{"chat_key":"wrong","callback_token_hash":"test-quote-token"}') IS NULL, 'chat binding';
    ASSERT reserve_customer_write(callback || '{"actor_key":"wrong","callback_token_hash":"test-quote-token"}') IS NULL, 'customer ownership';
    quote_op := reserve_customer_write(callback || '{"callback_token_hash":"test-quote-token"}');
    ASSERT quote_op IS NOT NULL, 'quote reserved';
    ASSERT reserve_customer_write(callback || '{"callback_token_hash":"test-quote-token"}') = quote_op, 'quote replay';
    ASSERT (SELECT state = 'pending' FROM pending_proposals WHERE proposal_id = 'test-quote'), 'reserve is not success';

    INSERT INTO pending_proposals (proposal_id, actor_key, chat_key, session_id, version, action, expires_at,
        state, source_hash, snapshot_json, token_hash)
    SELECT 'test-order-' || i, callback->>'actor_key', callback->>'chat_key', callback->>'session_id', 1, 'order',
        clock_timestamp() + (i || ' hours')::INTERVAL, 'pending', 'test-source',
        snap || jsonb_build_object('quote_id', 'QUO-' || quote_op), 'test-order-token-' || i FROM generate_series(1, 2) AS i;
    ASSERT reserve_customer_write(callback || '{"callback_token_hash":"test-order-token-1"}') IS NULL, 'no order without successful quote';

    result := claim_sheet_write(admin_op);
    lease := (result->>'claim_token')::UUID;
    ASSERT result->>'route' = 'send', 'first claim can send';
    ASSERT claim_sheet_write(quote_op)->>'status' = 'conflict', 'busy lease must reject claim';
    ASSERT (SELECT state = 'pending' AND attempts = 1 FROM operations WHERE operation_id = quote_op), 'busy lease cannot strand operation';
    ASSERT finish_sheet_write(admin_op, lease, 'failed') = 'failed', 'release after validation failure';

    result := claim_sheet_write(quote_op);
    lease := (result->>'claim_token')::UUID;
    ASSERT result->>'route' = 'send', 'blocked operation is claimable';
    quote_manifest := jsonb_build_object('operation_id', quote_op, 'tabs', jsonb_build_array('Quotes', 'QuoteDetails', 'Audit'));
    ASSERT arm_sheet_write(quote_op, lease, quote_manifest), 'persist before send';
    ASSERT NOT arm_sheet_write(quote_op, lease, quote_manifest), 'arming is one-shot';
    ASSERT finish_sheet_write(quote_op, lease, 'uncertain') = 'uncertain', 'ambiguous outcome persists';
    ASSERT (SELECT state = 'pending' FROM pending_proposals WHERE proposal_id = 'test-quote'), 'uncertain is not consumption';
    old_lease := lease;
    result := claim_sheet_write(quote_op);
    lease := (result->>'claim_token')::UUID;
    ASSERT result->>'route' = 'reconcile' AND result->'expected_manifest_json' = quote_manifest, 'armed replay is read-only';
    ASSERT finish_sheet_write(quote_op, old_lease, 'succeeded') = 'uncertain', 'old lease cannot report success';
    ASSERT finish_sheet_write(quote_op, lease, 'reconciled_succeeded') = 'reconciled_succeeded', 'durable reconciliation';
    ASSERT claim_sheet_write(quote_op)->>'status' = 'reconciled_succeeded', 'terminal replay cannot send';
    ASSERT (SELECT state = 'consumed' FROM pending_proposals WHERE proposal_id = 'test-quote'), 'consume only on verified success';

    UPDATE pending_proposals SET snapshot_json = snapshot_json || '{"sale_total":"501"}' WHERE proposal_id = 'test-order-1';
    ASSERT reserve_customer_write(callback || '{"callback_token_hash":"test-order-token-1"}') IS NULL, 'order must match accepted snapshot';
    UPDATE pending_proposals SET snapshot_json = snap || jsonb_build_object('quote_id', 'QUO-' || quote_op) WHERE proposal_id = 'test-order-1';
    order_op := reserve_customer_write(callback || '{"callback_token_hash":"test-order-token-1"}');
    ASSERT order_op IS NOT NULL AND order_op <> quote_op, 'order has a separate operation';
    ASSERT reserve_customer_write(callback || '{"callback_token_hash":"test-order-token-2"}') = order_op, 'a different order token cannot create another order';
    ASSERT reserve_customer_write(callback || '{"callback_token_hash":"test-order-token-2"}') = order_op, 'order replay with different token expiry';
    ASSERT (SELECT idempotency_key = 'order:QUO-' || quote_op AND intent_json->'accepted_quote_manifest' = quote_manifest
            FROM operations WHERE operation_id = order_op), 'order keyed by accepted quote';
    result := claim_sheet_write(order_op);
    ASSERT result->>'route' = 'send', 'order lease';
    UPDATE sessions SET closed_at = clock_timestamp() WHERE session_id = callback->>'session_id';
    ASSERT reserve_customer_write(callback || '{"callback_token_hash":"test-order-token-1"}') IS NULL, 'closed session cannot confirm';
    ASSERT NOT arm_sheet_write(order_op, (result->>'claim_token')::UUID, jsonb_build_object('operation_id', order_op)), 'rotation before send invalidates reserved order';
    ASSERT (SELECT holder_operation_id IS NULL FROM writer_lease WHERE lease_name = 'sheets_writer'), 'rejected authorization releases lease';
END;
$$;

ROLLBACK;
