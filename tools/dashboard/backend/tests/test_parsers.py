"""Tests for honest resource parsing (schema v5/v6), harness telemetry, and timeline correlation."""

from __future__ import annotations

import json
from pathlib import Path

from app.parsers.artifacts import is_sensitive_artifact, redact_secrets, safe_resolve_under
from app.parsers.resources import load_monitor_series
from app.parsers.timeline import build_run_timeline


def test_schema_v6_nullable_baseline_and_gpu_separation(tmp_path: Path) -> None:
    mon_dir = tmp_path / "monitor"
    mon_dir.mkdir()
    (mon_dir / "index.json").write_text(
        json.dumps(
            {
                "scope": "task",
                "schema_version": 6,
                "run_id": "run-1",
                "task_id": "task-a",
                "status": "succeeded",
                "interval_milliseconds": 1000,
                "sample_count": 3,
                "resources_file": "resources.jsonl",
                "components": [
                    {
                        "component": "sandbox",
                        "substrate": "docker-cgroup",
                        "runtime_id": "sb-1",
                        "runtime_name": "aries-sb-1",
                        "sample_count": 2,
                        "first_second": 0,
                        "last_second": 1,
                    },
                    {
                        "component": "gpu",
                        "substrate": "nvidia-smi",
                        "runtime_id": "GPU-1",
                        "runtime_name": "NVIDIA H100",
                        "sample_count": 1,
                        "first_second": 1,
                        "last_second": 1,
                    },
                ],
            }
        )
    )
    rows = [
        # Baseline sample omits cpu_percent
        {
            "scope": "task",
            "run_id": "run-1",
            "sequence": 0,
            "second": 0,
            "time": "2026-12-01T00:00:00Z",
            "task_id": "task-a",
            "component": "sandbox",
            "substrate": "docker-cgroup",
            "runtime_id": "sb-1",
            "runtime_name": "aries-sb-1",
            "cpu_usage_nanoseconds": 100,
            "memory_usage_bytes": 4096,
            "memory_limit_bytes": 8192,
        },
        # True measured 0.0% idle CPU after baseline
        {
            "scope": "task",
            "run_id": "run-1",
            "sequence": 1,
            "second": 1,
            "time": "2026-12-01T00:00:01Z",
            "task_id": "task-a",
            "component": "sandbox",
            "substrate": "docker-cgroup",
            "runtime_id": "sb-1",
            "runtime_name": "aries-sb-1",
            "cpu_usage_nanoseconds": 100,
            "cpu_percent": 0.0,
            "memory_usage_bytes": 4096,
            "memory_limit_bytes": 8192,
        },
        # GPU sample has no CPU/memory fields
        {
            "scope": "task",
            "run_id": "run-1",
            "sequence": 2,
            "second": 1,
            "time": "2026-12-01T00:00:01Z",
            "task_id": "task-a",
            "component": "gpu",
            "substrate": "nvidia-smi",
            "runtime_id": "GPU-1",
            "runtime_name": "NVIDIA H100",
            "gpu": {
                "index": 0,
                "uuid": "GPU-1",
                "utilization_percent": 65.5,
                "memory_usage_bytes": 1024,
                "memory_total_bytes": 8192,
            },
        },
    ]
    (mon_dir / "resources.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    series = load_monitor_series(mon_dir)
    assert series.schema_version == 6
    assert series.status == "succeeded"
    assert series.substrates == ["docker-cgroup", "nvidia-smi"]
    assert len(series.points) == 3

    baseline_pt, idle_pt, gpu_pt = series.points
    assert baseline_pt.is_cpu_baseline is True
    assert baseline_pt.cpu_percent is None
    assert idle_pt.is_cpu_baseline is False
    assert idle_pt.cpu_percent == 0.0
    assert gpu_pt.cpu_percent is None
    assert gpu_pt.memory_usage_bytes is None
    assert gpu_pt.gpu is not None and gpu_pt.gpu.utilization_percent == 65.5


def test_unsupported_monitor_never_fabricates_zero(tmp_path: Path) -> None:
    mon_dir = tmp_path / "monitor"
    mon_dir.mkdir()
    (mon_dir / "index.json").write_text(
        json.dumps(
            {
                "scope": "task",
                "schema_version": 6,
                "status": "unsupported",
                "reason": "no cgroups v2 available",
                "sample_count": 0,
            }
        )
    )
    series = load_monitor_series(mon_dir)
    assert series.status == "unsupported"
    assert series.reason == "no cgroups v2 available"
    assert series.points == []
    assert series.components == []


def test_timeline_correlation_and_filters(tmp_path: Path) -> None:
    run_dir = tmp_path / "run-1"
    (run_dir / "task-1" / "bridge").mkdir(parents=True)
    (run_dir / "task-1" / "evaluation").mkdir(parents=True)
    (run_dir / "aries.log").write_text(
        json.dumps({"level": "info", "msg": "task started", "task_id": "task-1", "time": "2026-12-01T00:00:00Z"})
        + "\n"
    )
    (run_dir / "task-1" / "bridge" / "tool-calls.jsonl").write_text(
        json.dumps(
            {
                "sequence": 1,
                "started_at": "2026-12-01T00:00:02Z",
                "timestamp": "2026-12-01T00:00:02.100Z",
                "operation_class": "exec",
                "command": "git status",
                "exit_code": 1,
                "duration_ms": 100,
                "status": "completed",
                "tool_call_id": "call_123",
            }
        )
        + "\n"
    )
    (run_dir / "task-1" / "evaluation" / "ctrf.json").write_text(
        json.dumps({"results": {"tests": [{"name": "test_git_clean", "status": "passed", "duration": 15}]}})
    )

    all_events = build_run_timeline(run_dir, task_id="task-1")
    assert len(all_events) == 3
    tool_ev = next(e for e in all_events if e.phase == "tool")
    assert tool_ev.correlation_mode == "exact"
    assert tool_ev.tool_call_id == "call_123"
    assert tool_ev.status == "error"

    only_errors = build_run_timeline(run_dir, task_id="task-1", categories={"errors"})
    assert [e.id for e in only_errors] == [tool_ev.id]


def test_secret_redaction_and_safe_paths(tmp_path: Path) -> None:
    assert "[REDACTED]" in redact_secrets("Authorization: Bearer sk-test-1234567890abcdef")
    assert is_sensitive_artifact("task-1/bridge/ssh_raw.log") is True
    assert is_sensitive_artifact("task-1/bridge/tool-calls.jsonl") is False
    try:
        safe_resolve_under(tmp_path, "../etc/passwd")
        raise AssertionError("expected traversal rejection")
    except ValueError:
        pass
