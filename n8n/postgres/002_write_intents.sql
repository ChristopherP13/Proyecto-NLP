-- Legacy previews/operations deliberately have NULL intent and cannot be executed.
ALTER TABLE admin_write_previews ADD COLUMN IF NOT EXISTS payload_json JSONB;
ALTER TABLE admin_write_previews ADD COLUMN IF NOT EXISTS actor_key TEXT;
ALTER TABLE admin_write_previews ADD COLUMN IF NOT EXISTS operation_id TEXT REFERENCES operations;
ALTER TABLE pending_proposals ADD COLUMN IF NOT EXISTS operation_id TEXT REFERENCES operations;
ALTER TABLE pending_proposals ADD COLUMN IF NOT EXISTS confirmation_hash TEXT;
ALTER TABLE operations ADD COLUMN IF NOT EXISTS intent_json JSONB;
ALTER TABLE operations ADD COLUMN IF NOT EXISTS reconciled BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE writer_lease ADD COLUMN IF NOT EXISTS claim_token UUID;

CREATE OR REPLACE FUNCTION reserve_admin_write(req JSONB) RETURNS TEXT
LANGUAGE plpgsql AS $$
DECLARE
    p admin_write_previews%ROWTYPE;
    op_id TEXT;
BEGIN
    IF req->'confirmed' IS DISTINCT FROM 'true'::JSONB THEN RETURN NULL; END IF;
    SELECT * INTO p FROM admin_write_previews WHERE preview_id = req->>'preview_id' FOR UPDATE;
    IF NOT FOUND OR p.expires_at <= clock_timestamp()
       OR p.actor_key IS NULL OR p.actor_key IS DISTINCT FROM req->>'actor_key'
       OR p.admin_session IS DISTINCT FROM req->>'admin_session'
       OR p.action IS DISTINCT FROM req->>'action'
       OR p.target_id IS DISTINCT FROM req->>'target_id'
       OR p.target_version::TEXT IS DISTINCT FROM req->>'target_version'
       OR p.payload_json IS NULL OR p.payload_json IS DISTINCT FROM req->'payload'
       OR p.action NOT IN ('update_order_status', 'upsert_supplier', 'upsert_offer') THEN
        RETURN NULL;
    END IF;
    IF p.state = 'consumed' THEN RETURN p.operation_id; END IF;
    IF p.state <> 'pending' THEN RETURN NULL; END IF;

    op_id := 'OP-' || gen_random_uuid();
    INSERT INTO operations (operation_id, idempotency_key, actor_key, action, target_id,
                            payload_hash, expected_manifest_json, state, intent_json)
    VALUES (op_id, 'admin:' || p.preview_id, p.actor_key, p.action, p.target_id, p.payload_hash, '{}', 'pending',
            jsonb_build_object('payload', p.payload_json, 'version', p.target_version,
                'session_id', p.admin_session, 'request_id', req->>'requestId', 'expires_at', p.expires_at));
    UPDATE admin_write_previews SET state = 'consumed', operation_id = op_id WHERE preview_id = p.preview_id;
    RETURN op_id;
END;
$$;

CREATE OR REPLACE FUNCTION reserve_customer_write(req JSONB) RETURNS TEXT
LANGUAGE plpgsql AS $$
DECLARE
    p pending_proposals%ROWTYPE;
    q operations%ROWTYPE;
    op_id TEXT;
    idem TEXT;
    target TEXT;
    binding TEXT;
BEGIN
    -- Lock in the same order as session rotation. A token is opaque and action-specific.
    PERFORM 1 FROM sessions WHERE session_id = req->>'session_id' AND actor_key = req->>'actor_key'
        AND channel = 'telegram' AND closed_at IS NULL FOR SHARE;
    IF NOT FOUND THEN RETURN NULL; END IF;
    SELECT * INTO p FROM pending_proposals WHERE token_hash = req->>'callback_token_hash'
        AND actor_key = req->>'actor_key' AND chat_key = req->>'chat_key'
        AND session_id = req->>'session_id' FOR UPDATE;
    IF NOT FOUND OR p.state NOT IN ('pending', 'consumed') OR p.expires_at <= clock_timestamp()
        OR jsonb_typeof(p.snapshot_json) <> 'object' THEN RETURN NULL; END IF;
    binding := encode(sha256(convert_to(jsonb_build_array(p.proposal_id, p.actor_key, p.chat_key,
        p.session_id, p.action, p.version, extract(epoch FROM p.expires_at), p.source_hash,
        p.snapshot_json)::TEXT, 'UTF8')), 'hex');
    IF p.operation_id IS NOT NULL THEN
        -- An issued token must not acquire different meaning after reservation.
        RETURN CASE WHEN p.confirmation_hash = binding THEN p.operation_id ELSE NULL END;
    END IF;
    IF p.state <> 'pending' THEN RETURN NULL; END IF;

    CASE p.action
        WHEN 'quote' THEN
            target := p.proposal_id;
            idem := 'quote:' || target || ':v' || p.version;
        WHEN 'order' THEN
            target := p.snapshot_json->>'quote_id';
            SELECT * INTO q FROM operations WHERE operation_id = substring(target FROM 5)
                AND target = 'QUO-' || operation_id AND action = 'quote' AND state = 'succeeded'
                AND actor_key = p.actor_key AND intent_json->>'session_id' = p.session_id
                AND intent_json->>'chat_key' = p.chat_key AND intent_json->>'version' = p.version::TEXT
                AND intent_json->>'source_hash' = p.source_hash
                AND intent_json->'snapshot' = p.snapshot_json - 'quote_id' FOR UPDATE;
            IF NOT FOUND THEN RETURN NULL; END IF;
            idem := 'order:' || target;
        ELSE RETURN NULL;
    END CASE;

    SELECT operation_id INTO op_id FROM operations WHERE idempotency_key = idem
        AND actor_key = p.actor_key AND target_id = target AND action = p.action
        AND intent_json->'snapshot' = p.snapshot_json;
    IF op_id IS NULL THEN
        op_id := 'OP-' || gen_random_uuid();
        INSERT INTO operations (operation_id, idempotency_key, actor_key, action, target_id,
                                payload_hash, expected_manifest_json, state, intent_json)
        VALUES (op_id, idem, p.actor_key, p.action, target,
                encode(sha256(convert_to(p.snapshot_json::TEXT, 'UTF8')), 'hex'), '{}', 'pending',
                jsonb_build_object('snapshot', p.snapshot_json, 'version', p.version, 'proposal_id', p.proposal_id,
                  'session_id', p.session_id, 'chat_key', p.chat_key, 'source_hash', p.source_hash,
                  'request_id', req->>'requestId', 'expires_at', p.expires_at,
                  'accepted_quote_manifest', q.expected_manifest_json));
    END IF;
    UPDATE pending_proposals SET operation_id = op_id, confirmation_hash = binding,
        state = CASE WHEN EXISTS (SELECT 1 FROM operations WHERE operation_id = op_id AND state = 'succeeded')
                     THEN 'consumed' ELSE 'pending' END,
        consumed_at = (SELECT updated_at FROM operations WHERE operation_id = op_id AND state = 'succeeded')
    WHERE proposal_id = p.proposal_id;
    RETURN op_id;
END;
$$;

CREATE OR REPLACE FUNCTION claim_sheet_write(op_id TEXT) RETURNS JSONB
LANGUAGE plpgsql AS $$
DECLARE
    lease writer_lease%ROWTYPE;
    op operations%ROWTYPE;
    token UUID;
    route TEXT;
BEGIN
    SELECT * INTO lease FROM writer_lease WHERE lease_name = 'sheets_writer' FOR UPDATE;
    IF NOT FOUND THEN RETURN jsonb_build_object('status', 'error'); END IF;
    SELECT * INTO op FROM operations WHERE operation_id = op_id FOR UPDATE;
    IF NOT FOUND OR op.intent_json IS NULL THEN RETURN jsonb_build_object('status', 'error'); END IF;
    IF op.state IN ('succeeded', 'failed', 'quarantined') THEN
        RETURN jsonb_build_object('status', CASE WHEN op.reconciled THEN 'reconciled_succeeded' ELSE op.state END);
    END IF;
    IF lease.holder_operation_id IS NOT NULL AND lease.lease_until > clock_timestamp() THEN
        RETURN jsonb_build_object('status', 'conflict');
    END IF;
    -- An armed operation is never sent again, even if the execution died before HTTP.
    route := CASE WHEN op.expected_manifest_json <> '{}' THEN 'reconcile' ELSE 'send' END;
    IF route = 'send' AND EXISTS (SELECT 1 FROM operations other WHERE other.operation_id <> op_id
        AND other.action = op.action AND other.target_id = op.target_id
        AND other.expected_manifest_json <> '{}' AND other.state IN ('writing', 'uncertain', 'quarantined')) THEN
        RETURN jsonb_build_object('status', 'conflict');
    END IF;
    IF route = 'send' AND (op.state NOT IN ('pending', 'writing') OR
        COALESCE((op.intent_json->>'expires_at')::TIMESTAMPTZ, '-infinity') <= clock_timestamp()) THEN
        RETURN jsonb_build_object('status', 'failed');
    END IF;
    token := gen_random_uuid();
    UPDATE writer_lease SET holder_operation_id = op_id, claim_token = token,
        lease_until = clock_timestamp() + INTERVAL '120 seconds' WHERE lease_name = 'sheets_writer';
    UPDATE operations SET state = CASE WHEN route = 'send' THEN 'writing' ELSE 'uncertain' END,
        attempts = attempts + CASE WHEN op.state = 'pending' THEN 0 ELSE 1 END,
        updated_at = clock_timestamp() WHERE operation_id = op_id;
    RETURN to_jsonb(op) || jsonb_build_object('route', route, 'claim_token', token);
END;
$$;

-- Write permission is fenced and the manifest is durable before the HTTP node can run.
CREATE OR REPLACE FUNCTION arm_sheet_write(op_id TEXT, token UUID, manifest JSONB) RETURNS BOOLEAN
LANGUAGE plpgsql AS $$
BEGIN
    PERFORM 1 FROM writer_lease WHERE lease_name = 'sheets_writer' AND holder_operation_id = op_id
        AND claim_token = token AND lease_until > clock_timestamp() FOR UPDATE;
    IF NOT FOUND OR manifest->>'operation_id' IS DISTINCT FROM op_id THEN RETURN FALSE; END IF;
    UPDATE operations op SET expected_manifest_json = manifest, updated_at = clock_timestamp()
        WHERE op.operation_id = op_id AND op.state = 'writing' AND op.expected_manifest_json = '{}'
          AND (op.intent_json->>'expires_at')::TIMESTAMPTZ > clock_timestamp()
          AND (op.action NOT IN ('quote', 'order') OR EXISTS (
              SELECT 1 FROM pending_proposals p JOIN sessions s ON s.session_id = p.session_id
              WHERE p.operation_id = op_id AND p.state = 'pending' AND p.actor_key = op.actor_key
                AND p.session_id = op.intent_json->>'session_id' AND p.expires_at > clock_timestamp()
                AND s.channel = 'telegram' AND s.actor_key = op.actor_key AND s.closed_at IS NULL
          ));
    IF NOT FOUND THEN
        UPDATE operations SET state = 'failed', updated_at = clock_timestamp()
            WHERE operation_id = op_id AND state = 'writing' AND expected_manifest_json = '{}';
        IF FOUND THEN
            UPDATE writer_lease SET holder_operation_id = NULL, claim_token = NULL, lease_until = NULL
                WHERE lease_name = 'sheets_writer';
        END IF;
        RETURN FALSE;
    END IF;
    UPDATE writer_lease SET lease_until = clock_timestamp() + INTERVAL '120 seconds' WHERE lease_name = 'sheets_writer';
    RETURN TRUE;
END;
$$;

CREATE OR REPLACE FUNCTION finish_sheet_write(op_id TEXT, token UUID, outcome TEXT) RETURNS TEXT
LANGUAGE plpgsql AS $$
DECLARE
    armed BOOLEAN;
BEGIN
    PERFORM 1 FROM writer_lease WHERE lease_name = 'sheets_writer' AND holder_operation_id = op_id
        AND claim_token = token AND lease_until > clock_timestamp() FOR UPDATE;
    IF NOT FOUND THEN RETURN 'uncertain'; END IF;
    SELECT expected_manifest_json <> '{}' INTO armed FROM operations WHERE operation_id = op_id
        AND state IN ('writing', 'uncertain') FOR UPDATE;
    IF NOT FOUND OR outcome IS NULL OR NOT (
        (armed AND outcome IN ('succeeded', 'reconciled_succeeded', 'uncertain', 'quarantined')) OR
        (NOT armed AND outcome IN ('pending', 'failed'))
    ) THEN RETURN 'uncertain'; END IF;
    UPDATE operations SET state = CASE WHEN outcome = 'reconciled_succeeded' THEN 'succeeded' ELSE outcome END,
        reconciled = outcome = 'reconciled_succeeded', updated_at = clock_timestamp() WHERE operation_id = op_id;
    IF outcome IN ('succeeded', 'reconciled_succeeded') THEN
        UPDATE pending_proposals SET state = 'consumed', consumed_at = clock_timestamp()
            WHERE operation_id = op_id AND state = 'pending';
    END IF;
    UPDATE writer_lease SET holder_operation_id = NULL, claim_token = NULL, lease_until = NULL
        WHERE lease_name = 'sheets_writer';
    RETURN outcome;
END;
$$;
