-- Persistent TTL cache for verified official USD/COP TRM snapshots.
-- Cache entries remain bounded both by TTL and official Colombia validity dates.

CREATE TABLE IF NOT EXISTS trm_cache (
    business_date DATE NOT NULL,
    currency_pair TEXT NOT NULL CHECK (currency_pair = 'USD/COP'),
    trm_value NUMERIC(18, 6) NOT NULL CHECK (trm_value > 0),
    unit TEXT NOT NULL CHECK (unit = 'COP'),
    valid_from DATE NOT NULL,
    valid_to DATE NOT NULL,
    source TEXT NOT NULL,
    retrieved_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    CHECK (valid_from <= business_date AND business_date <= valid_to),
    CHECK (expires_at > retrieved_at),
    PRIMARY KEY (business_date, currency_pair)
);

CREATE INDEX IF NOT EXISTS idx_trm_cache_expires_at
    ON trm_cache (expires_at);

CREATE OR REPLACE FUNCTION get_valid_trm_cache(
    p_business_date DATE,
    p_currency_pair TEXT DEFAULT 'USD/COP'
) RETURNS JSONB
LANGUAGE plpgsql AS $$
DECLARE
    entry trm_cache%ROWTYPE;
BEGIN
    SELECT * INTO entry
    FROM trm_cache
    WHERE business_date = p_business_date
      AND currency_pair = p_currency_pair;
    IF NOT FOUND THEN
        RETURN NULL;
    END IF;
    IF entry.valid_from > p_business_date
       OR entry.valid_to < p_business_date
       OR entry.expires_at <= clock_timestamp() THEN
        RETURN NULL;
    END IF;
    RETURN jsonb_build_object(
        'business_date', entry.business_date,
        'trm_pair', entry.currency_pair,
        'trm_value', trim(trailing '.' from trim(trailing '0' from entry.trm_value::TEXT)),
        'unit', entry.unit,
        'trm_valid_from', entry.valid_from,
        'trm_valid_to', entry.valid_to,
        'trm_source', entry.source,
        'trm_retrieved_at', entry.retrieved_at,
        'expires_at', entry.expires_at
    );
END;
$$;

CREATE OR REPLACE FUNCTION upsert_trm_cache(
    p_business_date DATE,
    p_currency_pair TEXT,
    p_trm_value NUMERIC,
    p_unit TEXT,
    p_valid_from DATE,
    p_valid_to DATE,
    p_source TEXT,
    p_retrieved_at TIMESTAMPTZ,
    p_ttl_seconds INTEGER DEFAULT 3600
) RETURNS JSONB
LANGUAGE plpgsql AS $$
DECLARE
    v_expires_at TIMESTAMPTZ;
    stored trm_cache%ROWTYPE;
BEGIN
    IF p_currency_pair IS DISTINCT FROM 'USD/COP' THEN
        RAISE EXCEPTION 'Unsupported currency pair: %', p_currency_pair;
    END IF;
    IF p_unit IS DISTINCT FROM 'COP' THEN
        RAISE EXCEPTION 'Unsupported TRM unit: %', p_unit;
    END IF;
    IF p_trm_value IS NULL OR p_trm_value <= 0 THEN
        RAISE EXCEPTION 'TRM value must be strictly positive';
    END IF;
    IF p_valid_from > p_business_date OR p_valid_to < p_business_date THEN
        RAISE EXCEPTION 'TRM validity interval does not cover %', p_business_date;
    END IF;
    IF p_ttl_seconds IS NULL OR p_ttl_seconds < 1 OR p_ttl_seconds > 86400 THEN
        RAISE EXCEPTION 'TRM cache TTL must stay between 1 and 86400 seconds';
    END IF;

    v_expires_at := LEAST(
        p_retrieved_at + make_interval(secs => p_ttl_seconds),
        ((p_valid_to + 1)::TIMESTAMP AT TIME ZONE 'America/Bogota')
    );
    IF v_expires_at <= p_retrieved_at THEN
        RAISE EXCEPTION 'Cannot cache TRM whose validity ends at or before retrieval';
    END IF;

    INSERT INTO trm_cache (
        business_date,
        currency_pair,
        trm_value,
        unit,
        valid_from,
        valid_to,
        source,
        retrieved_at,
        expires_at
    )
    VALUES (
        p_business_date,
        p_currency_pair,
        p_trm_value,
        p_unit,
        p_valid_from,
        p_valid_to,
        p_source,
        p_retrieved_at,
        v_expires_at
    )
    ON CONFLICT (business_date, currency_pair) DO UPDATE SET
        trm_value = EXCLUDED.trm_value,
        unit = EXCLUDED.unit,
        valid_from = EXCLUDED.valid_from,
        valid_to = EXCLUDED.valid_to,
        source = EXCLUDED.source,
        retrieved_at = EXCLUDED.retrieved_at,
        expires_at = EXCLUDED.expires_at
    RETURNING * INTO stored;

    RETURN jsonb_build_object(
        'business_date', stored.business_date,
        'trm_pair', stored.currency_pair,
        'trm_value', trim(trailing '.' from trim(trailing '0' from stored.trm_value::TEXT)),
        'unit', stored.unit,
        'trm_valid_from', stored.valid_from,
        'trm_valid_to', stored.valid_to,
        'trm_source', stored.source,
        'trm_retrieved_at', stored.retrieved_at,
        'expires_at', stored.expires_at
    );
END;
$$;
