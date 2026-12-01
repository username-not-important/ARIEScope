"""Chronological timeline merger and critical-path phase attribution."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from app.models.schemas import TimelineEvent
from app.parsers.artifacts import (
    discover_task_dirs,
    parse_evaluation_detail,
    parse_iso_timestamp,
    read_json_file,
    read_jsonl_file,
    redact_secrets,
)
from app.parsers.harness import parse_harness_telemetry


def classify_aries_log_event(row: dict[str, Any], index: int) -> TimelineEvent:
    msg = str(row.get("msg") or "lifecycle event")
    level = str(row.get("level") or "info").lower()
    ts = str(row.get("time") or "")
    task_id = row.get("task_id")
    msg_lower = msg.lower()

    phase = "infrastructure"
    if "model" in msg_lower or "preflight" in msg_lower or row.get("component") == "model_runtime":
        phase = "preflight"
    elif "sandbox" in msg_lower:
        phase = "sandbox"
    elif "harness" in msg_lower or "openclaw" in msg_lower or "hermes" in msg_lower or "codex" in msg_lower:
        phase = "harness"
    elif "evaluat" in msg_lower or "verif" in msg_lower:
        phase = "evaluation"
    elif "cleanup" in msg_lower or "stopped" in msg_lower or "removed" in msg_lower or "finished" in msg_lower:
        phase = "cleanup"

    status = "error" if level in {"error", "fatal", "panic"} else ("warn" if level in {"warn", "warning"} else "ok")
    if row.get("evaluation_status") == "failed" or row.get("harness_status") == "failed":
        status = "warn" if level == "info" else "error"

    summary_parts: list[str] = []
    for key in ("runtime_state", "harness_status", "evaluation_status", "cleanup_status", "error", "container"):
        val = row.get(key)
        if val:
            summary_parts.append(f"{key}={val}")

    details = {k: v for k, v in row.items() if k not in {"msg", "time", "level"}}
    return TimelineEvent(
        id=f"aries-log:{index}",
        timestamp=ts,
        phase=phase,
        source="aries.log",
        task_id=str(task_id) if task_id else None,
        title=msg,
        status=status,
        summary=", ".join(summary_parts) if summary_parts else None,
        details=details,
    )


def classify_tool_call_event(row: dict[str, Any], task_id: str) -> TimelineEvent:
    seq = row.get("sequence", 0)
    started_at = str(row.get("started_at") or row.get("timestamp") or "")
    op_class = str(row.get("operation_class") or row.get("request_type") or "exec")
    command = redact_secrets(str(row.get("command") or ""))
    path = str(row.get("path") or "")
    exit_code = row.get("exit_code")
    raw_status = str(row.get("status") or "completed")
    duration_ms = row.get("duration_ms")
    tool_call_id = row.get("tool_call_id")

    is_error = raw_status not in {"completed", "succeeded"} or (isinstance(exit_code, int) and exit_code != 0)
    status = "error" if is_error else "ok"

    first_line = command.splitlines()[0].strip() if command else path
    if len(first_line) > 84:
        first_line = first_line[:81] + "..."
    title = f"[{op_class}] {first_line}" if first_line else f"[{op_class}] sandbox call #{seq}"

    summary = (
        f"exit={exit_code} · {duration_ms}ms · stdout={row.get('stdout_bytes', 0)}B"
        if exit_code is not None
        else f"{raw_status} · {duration_ms}ms"
    )
    return TimelineEvent(
        id=f"bridge:{task_id}:{seq}",
        timestamp=started_at,
        phase="tool",
        source="bridge",
        task_id=task_id,
        title=title,
        status=status,
        duration_ms=float(duration_ms) if isinstance(duration_ms, (int, float)) else None,
        tool_call_id=str(tool_call_id) if tool_call_id else None,
        correlation_mode="exact" if tool_call_id else "inferred",
        summary=summary,
        details={
            "sequence": seq,
            "operation_class": op_class,
            "path": path,
            "workdir": row.get("workdir"),
            "command": command[:8000],
            "argv": row.get("argv"),
            "stdin_preview": redact_secrets(str(row.get("stdin") or ""))[:2000],
            "stdin_bytes": row.get("stdin_bytes"),
            "stdout_bytes": row.get("stdout_bytes"),
            "stderr_bytes": row.get("stderr_bytes"),
            "exit_code": exit_code,
            "status": raw_status,
            "error": row.get("error"),
            "sandbox_id": row.get("sandbox_id"),
            "ended_at": row.get("timestamp"),
        },
    )


def build_run_timeline(
    run_dir: Path,
    task_id: str | None = None,
    categories: set[str] | None = None,
) -> list[TimelineEvent]:
    """Merge lifecycle logs, tool calls, harness turns, and evaluation checks chronologically."""
    events: list[TimelineEvent] = []

    # 1. Lifecycle events from aries.log
    for idx, row in enumerate(read_jsonl_file(run_dir / "aries.log")):
        event = classify_aries_log_event(row, idx)
        if task_id and event.task_id and event.task_id != task_id:
            continue
        events.append(event)

    # 2. Per-task bridge tool calls, harness telemetry, and evaluation checks
    run_result = read_json_file(run_dir / "run-result.json")
    eval_blocks: dict[str, dict[str, Any]] = {}
    if isinstance(run_result, dict):
        for item in run_result.get("tasks") or []:
            if isinstance(item, dict) and item.get("task_id"):
                eval_blocks[str(item["task_id"])] = item.get("evaluation") or {}

    task_dirs = discover_task_dirs(run_dir)
    for tdir in task_dirs:
        tid = tdir.name
        if task_id and tid != task_id:
            continue

        # Bridge tool calls
        tool_path = tdir / "bridge" / "tool-calls.jsonl"
        for row in read_jsonl_file(tool_path):
            events.append(classify_tool_call_event(row, tid))

        # Harness telemetry (messages, model turns, OTel spans)
        harness_data = parse_harness_telemetry(tdir, tid)
        events.extend(harness_data.events)

        # Evaluation checks (anchored after last task event if present)
        eval_detail = parse_evaluation_detail(tdir, eval_blocks.get(tid))
        if eval_detail.checks:
            anchor_ts = ""
            for ev in reversed(events):
                if ev.task_id == tid and ev.timestamp:
                    anchor_ts = ev.timestamp
                    break
            for cidx, check in enumerate(eval_detail.checks):
                events.append(
                    TimelineEvent(
                        id=f"eval:{tid}:{cidx}",
                        timestamp=anchor_ts,
                        phase="evaluation",
                        source="evaluation",
                        task_id=tid,
                        title=f"Verifier check: {check.name}",
                        status="ok" if check.status == "passed" else ("error" if check.status == "failed" else "warn"),
                        duration_ms=check.duration_ms,
                        summary=check.message or check.status,
                        details={"status": check.status, "message": check.message, "trace": check.trace},
                    )
                )

    # Sort chronologically; tie-break by original insertion order
    indexed = list(enumerate(events))
    indexed.sort(
        key=lambda pair: (
            parse_iso_timestamp(pair[1].timestamp) is None,
            parse_iso_timestamp(pair[1].timestamp).timestamp()
            if parse_iso_timestamp(pair[1].timestamp) is not None
            else 0.0,
            pair[0],
        )
    )
    sorted_events = [item for _, item in indexed]

    # Compute elapsed_ms relative to earliest parsed timestamp
    first_dt = next(
        (dt for ev in sorted_events if (dt := parse_iso_timestamp(ev.timestamp)) is not None),
        None,
    )
    if first_dt is not None:
        first_epoch = first_dt.timestamp()
        for ev in sorted_events:
            dt = parse_iso_timestamp(ev.timestamp)
            if dt is not None:
                ev.elapsed_ms = round((dt.timestamp() - first_epoch) * 1000.0, 2)

    if categories:
        allowed = {c.lower() for c in categories}
        filtered: list[TimelineEvent] = []
        for ev in sorted_events:
            if "errors" in allowed and ev.status == "error" or "commands" in allowed and ev.phase == "tool" or "model" in allowed and ev.phase == "model" or "checks" in allowed and ev.phase == "evaluation" or "lifecycle" in allowed and ev.source == "aries.log" or "messages" in allowed and ev.source == "harness" or ev.phase in allowed:
                filtered.append(ev)
        return filtered

    return sorted_events


def compute_phase_durations_ms(run_dir: Path) -> dict[str, float]:
    """Summarize total durations across harness, tool calls, evaluation, and infrastructure."""
    totals: dict[str, float] = {}
    run_result = read_json_file(run_dir / "run-result.json")
    if isinstance(run_result, dict):
        infra = run_result.get("infrastructure") or {}
        if isinstance(infra, dict):
            if isinstance(infra.get("startup_duration"), (int, float)):
                totals["infra_startup"] = round(float(infra["startup_duration"]) / 1e6, 2)
            if isinstance(infra.get("cleanup_duration"), (int, float)):
                totals["infra_cleanup"] = round(float(infra["cleanup_duration"]) / 1e6, 2)
        harness_ms = 0.0
        eval_ms = 0.0
        for task in run_result.get("tasks") or []:
            if not isinstance(task, dict):
                continue
            h_dur = (task.get("harness") or {}).get("duration")
            e_dur = (task.get("evaluation") or {}).get("duration")
            if isinstance(h_dur, (int, float)):
                harness_ms += float(h_dur) / 1e6
            if isinstance(e_dur, (int, float)):
                eval_ms += float(e_dur) / 1e6
        if harness_ms > 0:
            totals["harness_total"] = round(harness_ms, 2)
        if eval_ms > 0:
            totals["evaluation"] = round(eval_ms, 2)

    tool_ms = 0.0
    for tdir in discover_task_dirs(run_dir):
        for row in read_jsonl_file(tdir / "bridge" / "tool-calls.jsonl"):
            dur = row.get("duration_ms")
            if isinstance(dur, (int, float)):
                tool_ms += float(dur)
    if tool_ms > 0:
        totals["sandbox_tools"] = round(tool_ms, 2)
        if "harness_total" in totals:
            totals["model_and_harness_overhead"] = round(max(0.0, totals["harness_total"] - tool_ms), 2)
    return totals
