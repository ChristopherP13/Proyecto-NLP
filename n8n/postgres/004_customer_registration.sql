-- Customer self-registration for the private Telegram channel.
-- Creates a durable, replay-safe writer operation keyed by (actor, Telegram update).
-- Commercial truth (the Customers row) is still written only by the serialized
-- sheets-writer workflow; PostgreSQL only stores the technical intent.

CREATE OR REPLACE FUNCTION reserve_customer_registration(req JSONB) RETURNS TEXT
LANGUAGE plpgsql AS $$
DECLARE
    op_id TEXT;
    idem TEXT;
    actor TEXT := req->>'actor_key';
    chat TEXT := req->>'chat_key';
    display TEXT := NULLIF(btrim(regexp_replace(COALESCE(req->>'display_name', ''), '[[:cntrl:]]', '', 'g')), '');
BEGIN
    IF actor IS NULL OR actor !~ '^[0-9]{1,20}$' OR chat IS NULL OR chat !~ '^-?[0-9]{1,20}$'
       OR (req->>'update_id') IS NULL OR (req->>'update_id') !~ '^[0-9]{1,20}$'
       OR (req->>'bot_id') IS NULL OR btrim(req->>'bot_id') = '' THEN
        RETURN NULL;
    END IF;
    -- Registration only concerns a private chat of the authenticated actor.
    IF chat <> actor THEN
        RETURN NULL;
    END IF;

    idem := 'register_customer:' || (req->>'bot_id') || ':' || (req->>'update_id');
    SELECT operation_id INTO op_id FROM operations WHERE idempotency_key = idem AND actor_key = actor;
    IF op_id IS NOT NULL THEN
        RETURN op_id;
    END IF;

    op_id := 'OP-' || gen_random_uuid();
    INSERT INTO operations (operation_id, idempotency_key, actor_key, action, target_id,
                            payload_hash, expected_manifest_json, state, intent_json)
    VALUES (op_id, idem, actor, 'register_customer', actor,
            encode(sha256(convert_to(jsonb_build_array(actor, chat, display)::TEXT, 'UTF8')), 'hex'),
            '{}', 'pending',
            jsonb_build_object(
                'payload', jsonb_build_object('chat_key', chat, 'display_name', display),
                'version', 1,
                'session_id', 'register:' || actor,
                'chat_key', chat,
                'request_id', COALESCE(NULLIF(req->>'requestId', ''), 'REG-' || op_id),
                'expires_at', clock_timestamp() + INTERVAL '10 minutes'));
    RETURN op_id;
END;
$$;
