"""Live PostgreSQL integration tests for SEC-01 technical state guarantees."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import BaseModel


class _ClaimResult(BaseModel):
    status: str | None = None
    route: str | None = None
    claim_token: str | None = None
    operation_id: str | None = None
    expected_manifest_json: dict[str, object] | None = None
    attempts: int | None = None


def _run_docker(
    *args: str,
    stdin_text: str | None = None,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    docker_bin = shutil.which("docker")
    assert docker_bin is not None, "docker executable not found"
    return subprocess.run(  # noqa: S603 - Fixed docker compose argv without shell.
        [docker_bin, "compose", *args],
        input=stdin_text,
        text=True,
        capture_output=True,
        check=check,
        timeout=30,
    )


def _run_psql(sql: str, **variables: str | int) -> str:
    psql_cmd = (
        'exec psql -q -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" -d "$POSTGRES_DB" "$@"'
    )
    psql_vars: list[str] = []
    for key, value in variables.items():
        psql_vars.extend(["-v", f"{key}={value}"])
    proc = _run_docker(
        "exec",
        "-T",
        "postgres",
        "sh",
        "-c",
        psql_cmd,
        "sh",
        *psql_vars,
        stdin_text=sql,
    )
    return proc.stdout.strip()


def _postgres_is_ready() -> bool:
    if shutil.which("docker") is None:
        return False
    proc = _run_docker(
        "exec",
        "-T",
        "postgres",
        "sh",
        "-c",
        'pg_isready -U "$POSTGRES_USER" -d "$POSTGRES_DB"',
        check=False,
    )
    return proc.returncode == 0


def _wait_postgres_ready(timeout_seconds: float = 30.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if _postgres_is_ready():
            return
        time.sleep(0.5)
    pytest.fail("PostgreSQL container did not become ready after restart")


def _cleanup_sec01_prefix(prefix: str) -> None:
    sql = """
    UPDATE writer_lease
    SET holder_operation_id = NULL,
        claim_token = NULL,
        lease_until = NULL
    WHERE lease_name = 'sheets_writer'
      AND (
        holder_operation_id LIKE :'prefix' || '%'
        OR holder_operation_id IN (
            SELECT operation_id FROM operations WHERE actor_key LIKE :'prefix' || '%'
        )
      );
    DELETE FROM pending_proposals
    WHERE proposal_id LIKE :'prefix' || '%' OR actor_key LIKE :'prefix' || '%';
    DELETE FROM admin_write_previews
    WHERE preview_id LIKE :'prefix' || '%' OR actor_key LIKE :'prefix' || '%';
    DELETE FROM operations WHERE actor_key LIKE :'prefix' || '%';
    DELETE FROM sessions WHERE session_id LIKE :'prefix' || '%';
    DELETE FROM telegram_updates WHERE bot_id LIKE :'prefix' || '%';
    """
    _ = _run_psql(sql, prefix=prefix)


def _seed_quote_proposal(prefix: str) -> tuple[str, dict[str, str]]:
    actor_key = f"{prefix}-actor"
    chat_key = f"{prefix}-chat"
    session_id = f"{prefix}-session"
    proposal_id = f"{prefix}-quote"
    token_hash = f"{prefix}-quote-token"
    snap = json.dumps({"customer_id": f"{prefix}-cust", "sale_total": "500"})
    sql = """
    INSERT INTO sessions (session_id, channel, actor_key)
    VALUES (:'session_id', 'telegram', :'actor_key');
    INSERT INTO pending_proposals (
        proposal_id, actor_key, chat_key, session_id, version, action,
        expires_at, state, source_hash, snapshot_json, token_hash
    )
    VALUES (
        :'proposal_id', :'actor_key', :'chat_key', :'session_id', 1, 'quote',
        clock_timestamp() + INTERVAL '1 hour', 'pending', :'source_hash',
        :'snap'::JSONB, :'token_hash'
    );
    """
    _ = _run_psql(
        sql,
        session_id=session_id,
        actor_key=actor_key,
        proposal_id=proposal_id,
        chat_key=chat_key,
        source_hash=f"{prefix}-src",
        snap=snap,
        token_hash=token_hash,
    )
    callback = {
        "actor_key": actor_key,
        "chat_key": chat_key,
        "session_id": session_id,
        "requestId": f"{prefix}-req",
        "callback_token_hash": token_hash,
    }
    return proposal_id, callback


@pytest.fixture
def pg_ready() -> None:
    if _postgres_is_ready():
        return
    if os.environ.get("PYME_REQUIRE_PG_INTEGRATION") == "1":
        pytest.fail(
            "PostgreSQL container is required when PYME_REQUIRE_PG_INTEGRATION=1"
        )
    pytest.skip("PostgreSQL container unavailable in current environment")


@pytest.mark.usefixtures("pg_ready")
def test_concurrent_telegram_update_dedupe_single_winner() -> None:
    prefix = f"sec01-{uuid4().hex[:8]}"
    bot_id = f"{prefix}-bot"
    update_id = 9001001
    workers = 8
    barrier = threading.Barrier(workers)

    def _claim_update(idx: int) -> str:
        _ = barrier.wait()
        sql = """
        INSERT INTO telegram_updates (
            bot_id, update_id, status, request_id, lease_until
        )
        VALUES (
            :'bot_id',
            :update_id,
            'processing',
            :'req_id',
            clock_timestamp() + INTERVAL '60 seconds'
        )
        ON CONFLICT (bot_id, update_id) DO NOTHING
        RETURNING request_id;
        """
        return _run_psql(
            sql,
            bot_id=bot_id,
            update_id=update_id,
            req_id=f"{prefix}-req-{idx}",
        )

    try:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(_claim_update, idx) for idx in range(workers)]
            results = [future.result() for future in futures]
        winners = [item for item in results if item]
        assert len(winners) == 1
        row = _run_psql(
            """
            SELECT count(*), min(status), min(attempts)
            FROM telegram_updates
            WHERE bot_id = :'bot_id' AND update_id = :update_id;
            """,
            bot_id=bot_id,
            update_id=update_id,
        )
        assert row == "1|processing|1"
    finally:
        _cleanup_sec01_prefix(prefix)


@pytest.mark.usefixtures("pg_ready")
def test_concurrent_reserve_and_lease_race() -> None:
    prefix = f"sec01-{uuid4().hex[:8]}"
    workers = 6
    reserve_barrier = threading.Barrier(workers)
    claim_barrier = threading.Barrier(workers)

    try:
        _, callback = _seed_quote_proposal(prefix)
        req_json = json.dumps(callback)

        def _reserve() -> str:
            _ = reserve_barrier.wait()
            return _run_psql(
                "SELECT reserve_customer_write(:'req_json'::JSONB);",
                req_json=req_json,
            )

        with ThreadPoolExecutor(max_workers=workers) as pool:
            reserve_futures = [pool.submit(_reserve) for _ in range(workers)]
            op_ids = [future.result() for future in reserve_futures]

        assert all(op_id for op_id in op_ids)
        assert len(set(op_ids)) == 1
        op_id = op_ids[0]
        op_count = _run_psql(
            "SELECT count(*) FROM operations WHERE operation_id = :'op_id';",
            op_id=op_id,
        )
        assert op_count == "1"

        def _claim() -> _ClaimResult:
            _ = claim_barrier.wait()
            raw = _run_psql(
                "SELECT claim_sheet_write(:'op_id')::TEXT;",
                op_id=op_id,
            )
            return _ClaimResult.model_validate_json(raw)

        with ThreadPoolExecutor(max_workers=workers) as pool:
            claim_futures = [pool.submit(_claim) for _ in range(workers)]
            claims = [future.result() for future in claim_futures]

        senders = [c for c in claims if c.route == "send"]
        conflicts = [c for c in claims if c.status == "conflict"]
        assert len(senders) == 1
        assert senders[0].claim_token
        assert len(conflicts) == workers - 1
    finally:
        _cleanup_sec01_prefix(prefix)


@pytest.mark.usefixtures("pg_ready")
def test_expired_lease_recovery_across_postgres_restart() -> None:
    prefix = f"sec01-{uuid4().hex[:8]}"
    bot_id = f"{prefix}-bot"
    update_id = 9001002

    try:
        proposal_id, callback = _seed_quote_proposal(prefix)
        op_id = _run_psql(
            "SELECT reserve_customer_write(:'req_json'::JSONB);",
            req_json=json.dumps(callback),
        )
        assert op_id

        claim1 = _ClaimResult.model_validate_json(
            _run_psql("SELECT claim_sheet_write(:'op_id')::TEXT;", op_id=op_id)
        )
        assert claim1.route == "send"
        assert claim1.claim_token is not None

        manifest = {
            "operation_id": op_id,
            "tabs": ["Quotes", "QuoteDetails", "Audit"],
        }
        armed = _run_psql(
            "SELECT arm_sheet_write(:'op_id', :'token'::UUID, :'manifest'::JSONB);",
            op_id=op_id,
            token=claim1.claim_token,
            manifest=json.dumps(manifest),
        )
        assert armed == "t"

        _ = _run_psql(
            """
            INSERT INTO telegram_updates (
                bot_id, update_id, status, request_id, lease_until
            )
            VALUES (
                :'bot_id',
                :update_id,
                'processing',
                :'req_id',
                clock_timestamp() - INTERVAL '10 seconds'
            );
            UPDATE writer_lease
            SET lease_until = clock_timestamp() - INTERVAL '5 seconds'
            WHERE lease_name = 'sheets_writer'
              AND holder_operation_id = :'op_id';
            """,
            bot_id=bot_id,
            update_id=update_id,
            req_id=f"{prefix}-initial",
            op_id=op_id,
        )

        _ = _run_docker("restart", "postgres")
        _wait_postgres_ready()

        stale_finish = _run_psql(
            "SELECT finish_sheet_write(:'op_id', :'token'::UUID, 'succeeded');",
            op_id=op_id,
            token=claim1.claim_token,
        )
        assert stale_finish == "uncertain"

        claim2 = _ClaimResult.model_validate_json(
            _run_psql("SELECT claim_sheet_write(:'op_id')::TEXT;", op_id=op_id)
        )
        assert claim2.route == "reconcile"
        assert claim2.claim_token is not None
        assert claim2.claim_token != claim1.claim_token
        assert claim2.expected_manifest_json == manifest

        finished = _run_psql(
            """
            SELECT finish_sheet_write(
                :'op_id', :'token'::UUID, 'reconciled_succeeded'
            );
            """,
            op_id=op_id,
            token=claim2.claim_token,
        )
        assert finished == "reconciled_succeeded"

        proposal_state = _run_psql(
            "SELECT state FROM pending_proposals WHERE proposal_id = :'proposal_id';",
            proposal_id=proposal_id,
        )
        assert proposal_state == "consumed"

        lease_holder = _run_psql(
            """
            SELECT COALESCE(holder_operation_id, '')
            FROM writer_lease
            WHERE lease_name = 'sheets_writer';
            """
        )
        assert lease_holder == ""

        reclaimed_attempt = _run_psql(
            """
            UPDATE telegram_updates
            SET status = 'processing',
                attempts = attempts + 1,
                lease_until = clock_timestamp() + INTERVAL '60 seconds'
            WHERE bot_id = :'bot_id'
              AND update_id = :update_id
              AND status = 'processing'
              AND lease_until <= clock_timestamp()
            RETURNING attempts;
            """,
            bot_id=bot_id,
            update_id=update_id,
        )
        assert reclaimed_attempt == "2"
    finally:
        _cleanup_sec01_prefix(prefix)


@pytest.mark.usefixtures("pg_ready")
def test_write_intents_sql_verification_passes() -> None:
    sql = Path("tests/verification/write_intents.sql").read_text(encoding="utf-8")
    _ = _run_psql(sql)


class _TrmCacheRow(BaseModel):
    business_date: str
    trm_pair: str
    trm_value: str
    unit: str
    trm_valid_from: str
    trm_valid_to: str
    trm_source: str
    trm_retrieved_at: str
    expires_at: str


@pytest.mark.usefixtures("pg_ready")
def test_trm_cache_ttl_and_validity_bounds_in_postgres() -> None:
    test_date = "2099-07-15"
    try:
        stored = _TrmCacheRow.model_validate_json(
            _run_psql(
                """
                SELECT upsert_trm_cache(
                    :'biz_date'::DATE,
                    'USD/COP',
                    3630.89,
                    'COP',
                    '2099-07-14'::DATE,
                    '2099-07-16'::DATE,
                    'https://www.datos.gov.co/resource/32sa-8pi3.json',
                    clock_timestamp(),
                    600
                )::TEXT;
                """,
                biz_date=test_date,
            )
        )
        assert stored.trm_pair == "USD/COP"
        assert stored.trm_value == "3630.89"
        assert stored.trm_valid_from == "2099-07-14"
        assert stored.trm_valid_to == "2099-07-16"

        cached_raw = _run_psql(
            "SELECT COALESCE(get_valid_trm_cache(:'biz_date'::DATE)::TEXT, '');",
            biz_date=test_date,
        )
        cached = _TrmCacheRow.model_validate_json(cached_raw)
        assert cached.trm_value == "3630.89"

        expired_raw = _run_psql(
            """
            UPDATE trm_cache
            SET retrieved_at = clock_timestamp() - INTERVAL '2 minutes',
                expires_at = clock_timestamp() - INTERVAL '1 second'
            WHERE business_date = :'biz_date'::DATE
              AND currency_pair = 'USD/COP';
            SELECT COALESCE(get_valid_trm_cache(:'biz_date'::DATE)::TEXT, '');
            """,
            biz_date=test_date,
        )
        assert expired_raw == ""

        invalid_proc = _run_docker(
            "exec",
            "-T",
            "postgres",
            "sh",
            "-c",
            (
                'exec psql -q -v ON_ERROR_STOP=1 -At -U "$POSTGRES_USER" '
                '-d "$POSTGRES_DB"'
            ),
            stdin_text="""
            SELECT upsert_trm_cache(
                '2099-07-20'::DATE,
                'USD/COP',
                3630.89,
                'COP',
                '2099-07-14'::DATE,
                '2099-07-16'::DATE,
                'https://www.datos.gov.co/resource/32sa-8pi3.json',
                clock_timestamp(),
                600
            );
            """,
            check=False,
        )
        assert invalid_proc.returncode != 0
    finally:
        _ = _run_psql(
            "DELETE FROM trm_cache WHERE business_date = :'biz_date'::DATE;",
            biz_date=test_date,
        )


@pytest.mark.usefixtures("pg_ready")
def test_reserve_customer_registration_idempotent_and_private_chat_only() -> None:
    prefix = f"sec01-reg-{uuid4().hex[:8]}"
    actor_id = "9001234567"
    bot_id = f"{prefix}-bot"
    req_json = json.dumps(
        {
            "actor_key": actor_id,
            "chat_key": actor_id,
            "display_name": "Cliente\nPrueba",
            "bot_id": bot_id,
            "update_id": "1001",
            "requestId": f"{prefix}-req",
        }
    )
    mismatch_json = json.dumps(
        {
            "actor_key": actor_id,
            "chat_key": "-100999888",
            "display_name": "Grupo",
            "bot_id": bot_id,
            "update_id": "1002",
            "requestId": f"{prefix}-req-bad",
        }
    )
    try:
        first_op = _run_psql(
            "SELECT COALESCE(reserve_customer_registration(:'req_json'::JSONB), '');",
            req_json=req_json,
        )
        assert first_op.startswith("OP-")

        replay_op = _run_psql(
            "SELECT COALESCE(reserve_customer_registration(:'req_json'::JSONB), '');",
            req_json=req_json,
        )
        assert replay_op == first_op

        rejected = _run_psql(
            "SELECT COALESCE(reserve_customer_registration(:'req_json'::JSONB), '');",
            req_json=mismatch_json,
        )
        assert rejected == ""

        row = _run_psql(
            """
            SELECT action || '|' || state || '|' ||
                   COALESCE(intent_json->'payload'->>'display_name', '')
            FROM operations
            WHERE operation_id = :'op_id';
            """,
            op_id=first_op,
        )
        assert row == "register_customer|pending|ClientePrueba"
    finally:
        _ = _run_psql(
            "DELETE FROM operations WHERE idempotency_key LIKE :'idem_prefix';",
            idem_prefix=f"register_customer:{bot_id}:%",
        )
