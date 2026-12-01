"""Postgres CRUD and query repository for indexed ARIES runs and tasks."""

from __future__ import annotations

import json
from typing import Any

from app.db.connection import Database
from app.models.schemas import (
    IsolationSummary,
    ObserverSummary,
    RunSummary,
    TaskOutcomeSummary,
)


class RunRepository:
    def __init__(self, db: Database) -> None:
        self._db = db

    def upsert_run(self, summary: RunSummary, tasks: list[TaskOutcomeSummary]) -> None:
        with self._db.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO runs (
                        run_id, name, status, started_at, finished_at, duration_ms,
                        harness_type, benchmark_type, model_provider, model_id,
                        bridge_type, deployment_backend, task_count,
                        harness_succeeded_count, evaluation_passed_count,
                        isolation_confirmed_count, cleanup_succeeded_count,
                        tool_call_count, observer_status, substrates,
                        live_validation_status, live_validation_category, error, indexed_at
                    ) VALUES (
                        %(run_id)s, %(name)s, %(status)s, %(started_at)s, %(finished_at)s, %(duration_ms)s,
                        %(harness_type)s, %(benchmark_type)s, %(model_provider)s, %(model_id)s,
                        %(bridge_type)s, %(deployment_backend)s, %(task_count)s,
                        %(harness_succeeded_count)s, %(evaluation_passed_count)s,
                        %(isolation_confirmed_count)s, %(cleanup_succeeded_count)s,
                        %(tool_call_count)s, %(observer_status)s, %(substrates)s::jsonb,
                        %(live_validation_status)s, %(live_validation_category)s, %(error)s, NOW()
                    )
                    ON CONFLICT (run_id) DO UPDATE SET
                        name = EXCLUDED.name,
                        status = EXCLUDED.status,
                        started_at = EXCLUDED.started_at,
                        finished_at = EXCLUDED.finished_at,
                        duration_ms = EXCLUDED.duration_ms,
                        harness_type = EXCLUDED.harness_type,
                        benchmark_type = EXCLUDED.benchmark_type,
                        model_provider = EXCLUDED.model_provider,
                        model_id = EXCLUDED.model_id,
                        bridge_type = EXCLUDED.bridge_type,
                        deployment_backend = EXCLUDED.deployment_backend,
                        task_count = EXCLUDED.task_count,
                        harness_succeeded_count = EXCLUDED.harness_succeeded_count,
                        evaluation_passed_count = EXCLUDED.evaluation_passed_count,
                        isolation_confirmed_count = EXCLUDED.isolation_confirmed_count,
                        cleanup_succeeded_count = EXCLUDED.cleanup_succeeded_count,
                        tool_call_count = EXCLUDED.tool_call_count,
                        observer_status = EXCLUDED.observer_status,
                        substrates = EXCLUDED.substrates,
                        live_validation_status = EXCLUDED.live_validation_status,
                        live_validation_category = EXCLUDED.live_validation_category,
                        error = EXCLUDED.error,
                        indexed_at = NOW()
                    """,
                    {
                        **summary.model_dump(exclude={"is_active", "substrates"}),
                        "substrates": json.dumps(summary.substrates),
                    },
                )
                cur.execute("DELETE FROM task_runs WHERE run_id = %s", (summary.run_id,))
                for task in tasks:
                    cur.execute(
                        """
                        INSERT INTO task_runs (
                            run_id, task_id, harness_status, harness_duration_ms,
                            isolation_status, harness_stopped, bridge_revoked,
                            evaluation_status, verifier_status, evaluation_duration_ms,
                            score, reward, cleanup_status, observer_status,
                            observer_reason, observer_sample_count, observer_schema_version,
                            substrates, tool_call_count, tool_error_count, error
                        ) VALUES (
                            %(run_id)s, %(task_id)s, %(harness_status)s, %(harness_duration_ms)s,
                            %(isolation_status)s, %(harness_stopped)s, %(bridge_revoked)s,
                            %(evaluation_status)s, %(verifier_status)s, %(evaluation_duration_ms)s,
                            %(score)s, %(reward)s, %(cleanup_status)s, %(observer_status)s,
                            %(observer_reason)s, %(observer_sample_count)s, %(observer_schema_version)s,
                            %(substrates)s::jsonb, %(tool_call_count)s, %(tool_error_count)s, %(error)s
                        )
                        """,
                        {
                            "run_id": summary.run_id,
                            "task_id": task.task_id,
                            "harness_status": task.harness_status,
                            "harness_duration_ms": task.harness_duration_ms,
                            "isolation_status": task.isolation.status,
                            "harness_stopped": task.isolation.harness_stopped,
                            "bridge_revoked": task.isolation.bridge_revoked,
                            "evaluation_status": task.evaluation_status,
                            "verifier_status": task.verifier_status,
                            "evaluation_duration_ms": task.evaluation_duration_ms,
                            "score": task.score,
                            "reward": task.reward,
                            "cleanup_status": task.cleanup_status,
                            "observer_status": task.observer.status,
                            "observer_reason": task.observer.reason,
                            "observer_sample_count": task.observer.sample_count,
                            "observer_schema_version": task.observer.schema_version,
                            "substrates": json.dumps(task.observer.substrates),
                            "tool_call_count": task.tool_call_count,
                            "tool_error_count": task.tool_error_count,
                            "error": task.error,
                        },
                    )
            conn.commit()

    def delete_run(self, run_id: str) -> int:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM runs WHERE run_id = %s", (run_id,))
            deleted = cur.rowcount
            conn.commit()
        return deleted

    def prune_missing_runs(self, valid_run_ids: set[str]) -> int:
        with self._db.pool.connection() as conn:
            with conn.cursor() as cur:
                if not valid_run_ids:
                    cur.execute("DELETE FROM runs")
                    deleted = cur.rowcount
                else:
                    cur.execute(
                        "DELETE FROM runs WHERE NOT (run_id = ANY(%s))",
                        (list(valid_run_ids),),
                    )
                    deleted = cur.rowcount
            conn.commit()
        return deleted

    def list_runs(
        self,
        *,
        status: str | None = None,
        harness: str | None = None,
        model: str | None = None,
        search: str | None = None,
        limit: int = 100,
    ) -> list[RunSummary]:
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            clauses.append("status = %s")
            params.append(status)
        if harness:
            clauses.append("harness_type = %s")
            params.append(harness)
        if model:
            clauses.append("model_id = %s")
            params.append(model)
        if search:
            clauses.append("(run_id ILIKE %s OR name ILIKE %s OR COALESCE(model_id, '') ILIKE %s)")
            like = f"%{search}%"
            params.extend([like, like, like])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        sql = f"""
            SELECT * FROM runs
            {where}
            ORDER BY COALESCE(started_at, run_id) DESC
            LIMIT %s
        """
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        return [self._row_to_run_summary(row) for row in rows]

    def get_run(self, run_id: str) -> RunSummary | None:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT * FROM runs WHERE run_id = %s", (run_id,))
            row = cur.fetchone()
        return self._row_to_run_summary(row) if row else None

    def list_tasks(self, run_id: str) -> list[TaskOutcomeSummary]:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT * FROM task_runs WHERE run_id = %s ORDER BY task_id ASC",
                (run_id,),
            )
            rows = cur.fetchall()
        return [self._row_to_task_summary(row) for row in rows]

    @staticmethod
    def _row_to_run_summary(row: dict[str, Any]) -> RunSummary:
        substrates = row.get("substrates")
        if isinstance(substrates, str):
            substrates = json.loads(substrates)
        return RunSummary(
            run_id=row["run_id"],
            name=row["name"],
            status=row["status"],
            started_at=row.get("started_at"),
            finished_at=row.get("finished_at"),
            duration_ms=row.get("duration_ms"),
            harness_type=row.get("harness_type"),
            benchmark_type=row.get("benchmark_type"),
            model_provider=row.get("model_provider"),
            model_id=row.get("model_id"),
            bridge_type=row.get("bridge_type"),
            deployment_backend=row.get("deployment_backend"),
            task_count=int(row.get("task_count") or 0),
            harness_succeeded_count=int(row.get("harness_succeeded_count") or 0),
            evaluation_passed_count=int(row.get("evaluation_passed_count") or 0),
            isolation_confirmed_count=int(row.get("isolation_confirmed_count") or 0),
            cleanup_succeeded_count=int(row.get("cleanup_succeeded_count") or 0),
            tool_call_count=int(row.get("tool_call_count") or 0),
            observer_status=row.get("observer_status") or "not_enabled",
            substrates=list(substrates or []),
            live_validation_status=row.get("live_validation_status"),
            live_validation_category=row.get("live_validation_category"),
            error=row.get("error"),
        )

    @staticmethod
    def _row_to_task_summary(row: dict[str, Any]) -> TaskOutcomeSummary:
        substrates = row.get("substrates")
        if isinstance(substrates, str):
            substrates = json.loads(substrates)
        return TaskOutcomeSummary(
            task_id=row["task_id"],
            harness_status=row.get("harness_status") or "not_started",
            harness_duration_ms=row.get("harness_duration_ms"),
            isolation=IsolationSummary(
                status=row.get("isolation_status") or "unknown",
                harness_stopped=row.get("harness_stopped"),
                bridge_revoked=row.get("bridge_revoked"),
            ),
            evaluation_status=row.get("evaluation_status") or "not_run",
            verifier_status=row.get("verifier_status"),
            evaluation_duration_ms=row.get("evaluation_duration_ms"),
            score=row.get("score"),
            reward=row.get("reward"),
            cleanup_status=row.get("cleanup_status") or "unknown",
            observer=ObserverSummary(
                status=row.get("observer_status") or "not_enabled",
                reason=row.get("observer_reason"),
                sample_count=int(row.get("observer_sample_count") or 0),
                schema_version=row.get("observer_schema_version"),
                substrates=list(substrates or []),
            ),
            tool_call_count=int(row.get("tool_call_count") or 0),
            tool_error_count=int(row.get("tool_error_count") or 0),
            error=row.get("error"),
        )
