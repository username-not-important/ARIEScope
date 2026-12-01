"""Postgres connection pool and schema bootstrap for the rebuildable run index."""

from __future__ import annotations

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS runs (
    run_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    duration_ms DOUBLE PRECISION,
    harness_type TEXT,
    benchmark_type TEXT,
    model_provider TEXT,
    model_id TEXT,
    bridge_type TEXT,
    deployment_backend TEXT,
    task_count INTEGER NOT NULL DEFAULT 0,
    harness_succeeded_count INTEGER NOT NULL DEFAULT 0,
    evaluation_passed_count INTEGER NOT NULL DEFAULT 0,
    isolation_confirmed_count INTEGER NOT NULL DEFAULT 0,
    cleanup_succeeded_count INTEGER NOT NULL DEFAULT 0,
    tool_call_count INTEGER NOT NULL DEFAULT 0,
    observer_status TEXT NOT NULL DEFAULT 'not_enabled',
    substrates JSONB NOT NULL DEFAULT '[]'::jsonb,
    live_validation_status TEXT,
    live_validation_category TEXT,
    error TEXT,
    indexed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS task_runs (
    run_id TEXT NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    task_id TEXT NOT NULL,
    harness_status TEXT NOT NULL DEFAULT 'not_started',
    harness_duration_ms DOUBLE PRECISION,
    isolation_status TEXT NOT NULL DEFAULT 'unknown',
    harness_stopped BOOLEAN,
    bridge_revoked BOOLEAN,
    evaluation_status TEXT NOT NULL DEFAULT 'not_run',
    verifier_status TEXT,
    evaluation_duration_ms DOUBLE PRECISION,
    score DOUBLE PRECISION,
    reward DOUBLE PRECISION,
    cleanup_status TEXT NOT NULL DEFAULT 'unknown',
    observer_status TEXT NOT NULL DEFAULT 'not_enabled',
    observer_reason TEXT,
    observer_sample_count INTEGER NOT NULL DEFAULT 0,
    observer_schema_version INTEGER,
    substrates JSONB NOT NULL DEFAULT '[]'::jsonb,
    tool_call_count INTEGER NOT NULL DEFAULT 0,
    tool_error_count INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    PRIMARY KEY (run_id, task_id)
);

CREATE INDEX IF NOT EXISTS idx_runs_started_at ON runs (started_at DESC);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs (status);
CREATE INDEX IF NOT EXISTS idx_runs_harness ON runs (harness_type);
CREATE INDEX IF NOT EXISTS idx_runs_model ON runs (model_id);

CREATE TABLE IF NOT EXISTS llm_settings (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    base_url TEXT NOT NULL,
    api_key_env TEXT NOT NULL,
    default_model TEXT,
    api_key_ciphertext TEXT,
    api_key_masked TEXT,
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""


class Database:
    """Thin wrapper over psycopg_pool with idempotent schema initialization."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._pool: ConnectionPool | None = None

    def open(self) -> None:
        if self._pool is not None:
            return
        self._pool = ConnectionPool(
            conninfo=self._dsn,
            min_size=1,
            max_size=8,
            kwargs={"row_factory": dict_row, "autocommit": False},
            open=True,
        )
        self.ensure_schema()

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool = None

    @property
    def pool(self) -> ConnectionPool:
        if self._pool is None:
            raise RuntimeError("Database pool is not opened")
        return self._pool

    def ensure_schema(self) -> None:
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA_SQL)
            conn.commit()

