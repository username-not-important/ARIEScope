"""Read-only indexer that extracts canonical run summaries from runs/ into Postgres."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from app.config import Settings
from app.db.repository import RunRepository
from app.models.schemas import (
    InfrastructureSummary,
    IsolationSummary,
    ObserverSummary,
    ReindexResponse,
    RunDetail,
    RunSummary,
    TaskOutcomeSummary,
)
from app.parsers.artifacts import (
    discover_task_dirs,
    list_run_artifacts,
    parse_iso_timestamp,
    read_json_file,
    read_jsonl_file,
)
from app.parsers.resources import load_monitor_series

_HARNESS_HINTS = ("openclaw", "hermes", "codex")
_BENCHMARK_MAP = {
    "tb2": "terminalbench2",
    "terminalbench": "terminalbench2",
    "drb": "deepresearchbench",
    "sbpro": "swebenchpro",
    "sweatlasqa": "sweatlasqa",
    "toolathlon": "toolathlon",
}


def _ns_to_ms(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value) / 1e6, 2)
    return None


def _infer_name_from_run_id(run_id: str) -> str:
    # Run IDs look like 20261201T045604.822754393Z-openclaw-tb2-fix-git-gapgpt
    match = re.match(r"^\d{8}T\d{6}(?:\.\d+)?Z-(.+)$", run_id)
    return match.group(1) if match else run_id


def _infer_metadata_from_name(name: str) -> tuple[str | None, str | None]:
    lower = name.lower()
    harness = next((h for h in _HARNESS_HINTS if h in lower), None)
    benchmark = next((b for token, b in _BENCHMARK_MAP.items() if token in lower), None)
    return harness, benchmark


def _infer_harness_from_task_dir(task_dir: Path) -> str | None:
    harness_dir = task_dir / "harness"
    if not harness_dir.is_dir():
        return None
    if (harness_dir / "openclaw.json").is_file():
        return "openclaw"
    if (harness_dir / "config.yaml").is_file() or (harness_dir / "gateway-output.txt").is_file():
        return "hermes"
    if (harness_dir / "codex.toml").is_file():
        return "codex"
    return None


def _parse_observer_block(
    observer_block: dict[str, Any] | None,
    monitor_dir: Path,
    scope: str,
) -> ObserverSummary:
    obs = observer_block or {}
    index_data = read_json_file(monitor_dir / "index.json")
    index_dict = index_data if isinstance(index_data, dict) else {}

    substrates: set[str] = set()
    for comp in index_dict.get("components") or []:
        if isinstance(comp, dict) and comp.get("substrate"):
            substrates.add(str(comp["substrate"]))

    status = str(obs.get("status") or index_dict.get("status") or "not_enabled")
    if status == "not_enabled" and (monitor_dir / "resources.jsonl").is_file():
        status = "running"

    schema_version = index_dict.get("schema_version")
    sample_count = obs.get("sample_count")
    if sample_count is None:
        sample_count = index_dict.get("sample_count", 0)

    duration_ms = _ns_to_ms(obs.get("duration") or index_dict.get("duration_nanoseconds"))
    return ObserverSummary(
        status=status,
        reason=obs.get("reason") or index_dict.get("reason"),
        error=obs.get("error") or index_dict.get("error"),
        sample_count=int(sample_count or 0),
        duration_ms=duration_ms,
        schema_version=int(schema_version) if isinstance(schema_version, int) else None,
        substrates=sorted(substrates),
    )


def _parse_infrastructure(run_dir: Path, run_result: dict[str, Any] | None) -> InfrastructureSummary | None:
    infra = (run_result or {}).get("infrastructure")
    infra_dir = run_dir / "infrastructure" / "bridge"
    if not isinstance(infra, dict) and not infra_dir.is_dir():
        return None
    infra = infra if isinstance(infra, dict) else {}
    cleanup = infra.get("cleanup") if isinstance(infra.get("cleanup"), dict) else {}
    return InfrastructureSummary(
        network_id=infra.get("network_id"),
        network_name=infra.get("network_name"),
        network_policy=infra.get("network_policy"),
        bridge_runtime_id=infra.get("bridge_runtime_id"),
        bridge_runtime_name=infra.get("bridge_runtime_name"),
        observer=_parse_observer_block(
            infra.get("observer") if isinstance(infra.get("observer"), dict) else None,
            infra_dir / "monitor",
            scope="run",
        ),
        cleanup_status=str(cleanup.get("status") or "unknown"),
        cleanup_error=cleanup.get("error"),
        startup_duration_ms=_ns_to_ms(infra.get("startup_duration")),
        cleanup_duration_ms=_ns_to_ms(infra.get("cleanup_duration")),
    )


def _count_tool_calls(task_dir: Path) -> tuple[int, int]:
    rows = read_jsonl_file(task_dir / "bridge" / "tool-calls.jsonl")
    total = len(rows)
    errs = sum(
        1
        for row in rows
        if str(row.get("status") or "completed") not in {"completed", "succeeded"}
        or (isinstance(row.get("exit_code"), int) and row["exit_code"] != 0)
    )
    return total, errs


def parse_run_directory(
    run_dir: Path,
    *,
    active_run_ids: set[str] | None = None,
    phoenix_ui_url: str | None = None,
) -> tuple[RunSummary, list[TaskOutcomeSummary], RunDetail]:
    """Read a run directory without modifying it and return normalized summary + detail."""
    run_id = run_dir.name
    active_ids = active_run_ids or set()
    is_active = run_id in active_ids

    run_result_raw = read_json_file(run_dir / "run-result.json")
    run_result = run_result_raw if isinstance(run_result_raw, dict) else None
    live_val_raw = read_json_file(run_dir / "live-validation.json")
    live_val = live_val_raw if isinstance(live_val_raw, dict) else None
    log_rows = read_jsonl_file(run_dir / "aries.log")

    name = str((run_result or {}).get("name") or _infer_name_from_run_id(run_id))
    for row in log_rows:
        if row.get("profile"):
            name = str(row["profile"])
            break

    started_at: str | None = None
    finished_at: str | None = None
    if log_rows:
        started_at = str(log_rows[0].get("time") or "") or None
        if not is_active and len(log_rows) > 1:
            finished_at = str(log_rows[-1].get("time") or "") or None

    duration_ms: float | None = None
    if started_at and finished_at:
        s_dt = parse_iso_timestamp(started_at)
        f_dt = parse_iso_timestamp(finished_at)
        if s_dt and f_dt:
            duration_ms = round(max(0.0, (f_dt.timestamp() - s_dt.timestamp()) * 1000.0), 2)

    harness_type, benchmark_type = _infer_metadata_from_name(name)
    model_provider = str(live_val.get("provider")) if live_val and live_val.get("provider") else None
    model_id = str(live_val.get("model")) if live_val and live_val.get("model") else None
    bridge_type: str | None = None
    deployment_backend: str | None = None

    for row in log_rows:
        if not model_provider and row.get("backend"):
            model_provider = str(row["backend"])

    infra_summary = _parse_infrastructure(run_dir, run_result)
    if infra_summary and infra_summary.bridge_runtime_id:
        deployment_backend = "docker"
    infra_runtime = read_json_file(run_dir / "infrastructure" / "bridge" / "runtime.json")
    if isinstance(infra_runtime, dict):
        if infra_runtime.get("bridge_type"):
            bridge_type = str(infra_runtime["bridge_type"])
        if infra_runtime.get("backend"):
            deployment_backend = str(infra_runtime["backend"])

    tasks: list[TaskOutcomeSummary] = []
    seen_task_ids: set[str] = set()
    if run_result and isinstance(run_result.get("tasks"), list):
        for item in run_result["tasks"]:
            if not isinstance(item, dict) or not item.get("task_id"):
                continue
            tid = str(item["task_id"])
            seen_task_ids.add(tid)
            tdir = run_dir / tid
            if not harness_type:
                harness_type = _infer_harness_from_task_dir(tdir)
            harness_blk = item.get("harness") if isinstance(item.get("harness"), dict) else {}
            iso_blk = item.get("isolation") if isinstance(item.get("isolation"), dict) else {}
            eval_blk = item.get("evaluation") if isinstance(item.get("evaluation"), dict) else {}
            cleanup_blk = item.get("cleanup") if isinstance(item.get("cleanup"), dict) else {}
            obs_blk = item.get("observer") if isinstance(item.get("observer"), dict) else {}

            tool_count, tool_errors = _count_tool_calls(tdir)
            obs_summary = _parse_observer_block(obs_blk, tdir / "monitor", scope="task")
            tasks.append(
                TaskOutcomeSummary(
                    task_id=tid,
                    harness_status=str(harness_blk.get("status") or "not_started"),
                    harness_duration_ms=_ns_to_ms(harness_blk.get("duration")),
                    final_response=harness_blk.get("final_response"),
                    isolation=IsolationSummary(
                        status=str(iso_blk.get("status") or "unknown"),
                        harness_stopped=iso_blk.get("harness_stopped"),
                        bridge_revoked=iso_blk.get("bridge_revoked"),
                        error=iso_blk.get("error"),
                    ),
                    evaluation_status=str(eval_blk.get("status") or "not_run"),
                    verifier_status=eval_blk.get("verifier_status"),
                    evaluation_duration_ms=_ns_to_ms(eval_blk.get("duration")),
                    score=float(eval_blk["score"]) if isinstance(eval_blk.get("score"), (int, float)) else None,
                    reward=float(eval_blk["reward"]) if isinstance(eval_blk.get("reward"), (int, float)) else None,
                    cleanup_status=str(cleanup_blk.get("status") or "unknown"),
                    observer=obs_summary,
                    tool_call_count=tool_count,
                    tool_error_count=tool_errors,
                    error=item.get("error"),
                )
            )

    # Also capture in-progress task directories that aren't in run-result.json yet
    for tdir in discover_task_dirs(run_dir):
        tid = tdir.name
        if tid in seen_task_ids:
            continue
        if not harness_type:
            harness_type = _infer_harness_from_task_dir(tdir)
        tool_count, tool_errors = _count_tool_calls(tdir)
        obs_summary = _parse_observer_block(None, tdir / "monitor", scope="task")
        tasks.append(
            TaskOutcomeSummary(
                task_id=tid,
                harness_status="running" if is_active else "incomplete",
                observer=obs_summary,
                tool_call_count=tool_count,
                tool_error_count=tool_errors,
            )
        )

    # Aggregate run-level status & counts
    live_val_status = str(live_val.get("status")) if live_val and live_val.get("status") else None
    live_val_category = str(live_val.get("category")) if live_val and live_val.get("category") else None
    run_error = (live_val.get("error") if live_val else None) or None

    if is_active:
        status = "running"
    elif run_result is None and live_val_status == "failed":
        status = "preflight_failed"
    elif run_result is None:
        status = "failed"
    else:
        any_task_error = any(t.error for t in tasks)
        infra_failed = infra_summary is not None and infra_summary.cleanup_status == "failed"
        status = "failed" if (any_task_error or infra_failed) else "completed"

    substrates: set[str] = set()
    if infra_summary:
        substrates.update(infra_summary.observer.substrates)
    for task in tasks:
        substrates.update(task.observer.substrates)

    # If schema v5 files had no explicit substrate tag, infer from deployment backend where known
    if not substrates and deployment_backend == "docker":
        for tdir in discover_task_dirs(run_dir):
            series = load_monitor_series(tdir / "monitor")
            if series.points:
                substrates.add("docker-cgroup (inferred)")
                break

    observer_statuses = [t.observer.status for t in tasks if t.observer.status != "not_enabled"]
    if infra_summary and infra_summary.observer.status != "not_enabled":
        observer_statuses.append(infra_summary.observer.status)
    if not observer_statuses:
        agg_observer = "not_enabled"
    elif "failed" in observer_statuses:
        agg_observer = "failed"
    elif "unsupported" in observer_statuses and "succeeded" not in observer_statuses:
        agg_observer = "unsupported"
    elif "running" in observer_statuses:
        agg_observer = "running"
    else:
        agg_observer = "succeeded"

    summary = RunSummary(
        run_id=run_id,
        name=name,
        status=status,
        started_at=started_at,
        finished_at=finished_at,
        duration_ms=duration_ms,
        harness_type=harness_type,
        benchmark_type=benchmark_type,
        model_provider=model_provider,
        model_id=model_id,
        bridge_type=bridge_type,
        deployment_backend=deployment_backend,
        task_count=len(tasks),
        harness_succeeded_count=sum(1 for t in tasks if t.harness_status == "succeeded"),
        evaluation_passed_count=sum(
            1
            for t in tasks
            if t.evaluation_status == "succeeded" and (t.reward is None or t.reward > 0)
        ),
        isolation_confirmed_count=sum(1 for t in tasks if t.isolation.status == "confirmed"),
        cleanup_succeeded_count=sum(1 for t in tasks if t.cleanup_status == "succeeded"),
        tool_call_count=sum(t.tool_call_count for t in tasks),
        observer_status=agg_observer,
        substrates=sorted(substrates),
        live_validation_status=live_val_status,
        live_validation_category=live_val_category,
        is_active=is_active,
        error=str(run_error) if run_error else None,
    )

    detail = RunDetail(
        summary=summary,
        live_validation=live_val,
        infrastructure=infra_summary,
        tasks=tasks,
        artifacts=list_run_artifacts(run_dir),
        phoenix_url=phoenix_ui_url,
    )
    return summary, tasks, detail


class RunIndexer:
    def __init__(self, settings: Settings, repo: RunRepository) -> None:
        self._settings = settings
        self._repo = repo

    def reindex_all(self, active_run_ids: set[str] | None = None) -> ReindexResponse:
        runs_dir = self._settings.runs_dir
        indexed_runs = 0
        indexed_tasks = 0
        valid_ids: set[str] = set()

        if runs_dir.is_dir():
            for child in sorted(runs_dir.iterdir()):
                if not child.is_dir() or child.name.startswith("."):
                    continue
                valid_ids.add(child.name)
                summary, tasks, _ = parse_run_directory(
                    child,
                    active_run_ids=active_run_ids,
                    phoenix_ui_url=self._settings.phoenix_ui_url,
                )
                self._repo.upsert_run(summary, tasks)
                indexed_runs += 1
                indexed_tasks += len(tasks)

        self._repo.prune_missing_runs(valid_ids)
        return ReindexResponse(
            indexed_runs=indexed_runs,
            indexed_tasks=indexed_tasks,
            runs_dir=str(runs_dir),
        )

    def index_single_run(self, run_id: str, active_run_ids: set[str] | None = None) -> RunDetail | None:
        run_dir = self._settings.runs_dir / run_id
        if not run_dir.is_dir():
            return None
        summary, tasks, detail = parse_run_directory(
            run_dir,
            active_run_ids=active_run_ids,
            phoenix_ui_url=self._settings.phoenix_ui_url,
        )
        self._repo.upsert_run(summary, tasks)
        return detail

