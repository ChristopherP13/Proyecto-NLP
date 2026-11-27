-- Technical state schema for PymePilot AI (idempotency, leases, sessions, previews)
-- Commercial truth remains exclusively in Google Sheets.

CREATE TABLE IF NOT EXISTS telegram_updates (
    bot_id TEXT NOT NULL,
    update_id BIGINT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('received', 'processing', 'completed', 'uncertain')),
    attempts INTEGER NOT NULL DEFAULT 1 CHECK (attempts >= 1),
    received_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at TIMESTAMPTZ,
    request_id TEXT NOT NULL,
    lease_until TIMESTAMPTZ,
    PRIMARY KEY (bot_id, update_id)
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    channel TEXT NOT NULL CHECK (channel IN ('telegram', 'admin')),
    actor_key TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    closed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_sessions_channel_actor
    ON sessions (channel, actor_key);

CREATE TABLE IF NOT EXISTS pending_proposals (
    proposal_id TEXT PRIMARY KEY,
    actor_key TEXT NOT NULL,
    chat_key TEXT NOT NULL,
    session_id TEXT NOT NULL,
    version INTEGER NOT NULL CHECK (version >= 1),
    action TEXT NOT NULL CHECK (action IN ('quote', 'order')),
    expires_at TIMESTAMPTZ NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'consumed', 'rejected', 'expired', 'superseded')),
    source_hash TEXT NOT NULL,
    snapshot_json JSONB NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    consumed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_pending_proposals_actor_state
    ON pending_proposals (actor_key, state);

CREATE TABLE IF NOT EXISTS admin_write_previews (
    preview_id TEXT PRIMARY KEY,
    admin_session TEXT NOT NULL,
    action TEXT NOT NULL,
    target_id TEXT NOT NULL,
    target_version INTEGER NOT NULL CHECK (target_version >= 1),
    payload_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'consumed', 'expired', 'rejected'))
);

CREATE INDEX IF NOT EXISTS idx_admin_write_previews_session
    ON admin_write_previews (admin_session, state);

CREATE TABLE IF NOT EXISTS operations (
    operation_id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    actor_key TEXT NOT NULL,
    action TEXT NOT NULL,
    target_id TEXT NOT NULL,
    payload_hash TEXT NOT NULL,
    expected_manifest_json JSONB NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('pending', 'writing', 'succeeded', 'failed', 'uncertain', 'quarantined')),
    attempts INTEGER NOT NULL DEFAULT 1 CHECK (attempts >= 1),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS writer_lease (
    lease_name TEXT PRIMARY KEY,
    holder_operation_id TEXT,
    lease_until TIMESTAMPTZ
);

INSERT INTO writer_lease (lease_name)
VALUES ('sheets_writer')
ON CONFLICT (lease_name) DO NOTHING;
