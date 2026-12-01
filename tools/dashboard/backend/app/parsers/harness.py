"""Harness-specific telemetry parsers (OpenClaw, Hermes, Codex/generic fallback)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.models.schemas import TimelineEvent
from app.parsers.artifacts import read_jsonl_file, redact_secrets


@dataclass
class HarnessTelemetry:
    events: list[TimelineEvent]
    total_tokens: int | None
    cached_tokens: int | None
    model_turns: int


def _ms_to_iso(ts_ms: int | float | None) -> str | None:
    if not isinstance(ts_ms, (int, float)) or ts_ms <= 0:
        return None
    dt = datetime.fromtimestamp(float(ts_ms) / 1000.0, tz=UTC)
    return dt.isoformat().replace("+00:00", "Z")


def _extract_content_text(content: Any) -> tuple[str, list[dict[str, Any]]]:
    """Extract readable text and structured tool calls from an LLM message content payload."""
    if isinstance(content, str):
        return redact_secrets(content), []
    if not isinstance(content, list):
        return "", []
    text_parts: list[str] = []
    tool_calls: list[dict[str, Any]] = []
    for block in content:
        if not isinstance(block, dict):
            continue
        btype = str(block.get("type") or "")
        if btype == "text" and isinstance(block.get("text"), str):
            text_parts.append(redact_secrets(block["text"]))
        elif btype == "thinking" and isinstance(block.get("thinking"), str):
            text_parts.append(f"[thinking] {redact_secrets(block['thinking'])}")
        elif btype in {"toolCall", "tool_use", "function_call"}:
            tool_calls.append(
                {
                    "id": block.get("id") or block.get("call_id"),
                    "name": block.get("name") or "tool",
                    "arguments": block.get("arguments") or block.get("input"),
                }
            )
    return "\n".join(p for p in text_parts if p).strip(), tool_calls


def _parse_openclaw_telemetry(harness_dir: Path, task_id: str) -> HarnessTelemetry | None:
    telemetry_dir = harness_dir / "telemetry"
    if not telemetry_dir.is_dir():
        return None
    session_files = [
        p
        for p in sorted(telemetry_dir.glob("*.jsonl"))
        if not p.name.endswith(".trajectory.jsonl")
    ]
    if not session_files:
        return None

    events: list[TimelineEvent] = []
    total_tokens = 0
    cached_tokens = 0
    has_usage = False
    model_turns = 0

    for sf in session_files:
        for idx, row in enumerate(read_jsonl_file(sf)):
            rtype = str(row.get("type") or "")
            ts = str(row.get("timestamp") or "")
            if rtype != "message":
                continue
            msg = row.get("message")
            if not isinstance(msg, dict):
                continue
            role = str(msg.get("role") or "unknown")
            if not ts:
                ts = _ms_to_iso(msg.get("timestamp")) or ""
            text, tool_calls = _extract_content_text(msg.get("content"))
            usage = msg.get("usage") if isinstance(msg.get("usage"), dict) else None
            if usage:
                has_usage = True
                total_tokens += int(usage.get("totalTokens") or usage.get("total_tokens") or 0)
                cached_tokens += int(usage.get("cacheRead") or usage.get("cached_tokens") or 0)

            if role == "assistant":
                model_turns += 1
                stop_reason = msg.get("stopReason") or msg.get("stop_reason")
                model_name = msg.get("model")
                title = f"Model turn #{model_turns}"
                if tool_calls:
                    names = ", ".join(str(tc.get("name") or "tool") for tc in tool_calls[:3])
                    title = f"Model turn #{model_turns} -> {names}"
                summary = text[:280] if text else (f"Requested {len(tool_calls)} tool call(s)" if tool_calls else "Empty assistant response")
                events.append(
                    TimelineEvent(
                        id=f"openclaw:{sf.stem}:{idx}",
                        timestamp=ts,
                        phase="model",
                        source="harness",
                        task_id=task_id,
                        title=title,
                        status="ok",
                        tool_call_id=str(tool_calls[0]["id"]) if len(tool_calls) == 1 and tool_calls[0].get("id") else None,
                        summary=summary,
                        details={
                            "role": role,
                            "model": model_name,
                            "stop_reason": stop_reason,
                            "usage": usage,
                            "text": text[:8000],
                            "tool_calls": tool_calls,
                        },
                    )
                )
            elif role == "user":
                events.append(
                    TimelineEvent(
                        id=f"openclaw:{sf.stem}:{idx}",
                        timestamp=ts,
                        phase="harness",
                        source="harness",
                        task_id=task_id,
                        title="Task prompt submitted",
                        status="info",
                        summary=text[:280] if text else "User prompt",
                        details={"role": role, "text": text[:8000]},
                    )
                )
            elif role in {"toolResult", "tool"}:
                is_error = bool(msg.get("isError"))
                details_obj = msg.get("details") if isinstance(msg.get("details"), dict) else {}
                duration_ms = details_obj.get("durationMs")
                tool_name = msg.get("toolName") or msg.get("name") or "tool"
                tool_call_id = msg.get("toolCallId") or msg.get("tool_call_id")
                events.append(
                    TimelineEvent(
                        id=f"openclaw:{sf.stem}:{idx}",
                        timestamp=ts,
                        phase="harness",
                        source="harness",
                        task_id=task_id,
                        title=f"Tool result: {tool_name}",
                        status="error" if is_error else "ok",
                        duration_ms=float(duration_ms) if isinstance(duration_ms, (int, float)) else None,
                        tool_call_id=str(tool_call_id) if tool_call_id else None,
                        summary=text[:280] if text else f"Exit code {details_obj.get('exitCode')}",
                        details={
                            "role": role,
                            "tool_name": tool_name,
                            "exit_code": details_obj.get("exitCode"),
                            "cwd": details_obj.get("cwd"),
                            "text": text[:8000],
                        },
                    )
                )

    return HarnessTelemetry(
        events=events,
        total_tokens=total_tokens if has_usage else None,
        cached_tokens=cached_tokens if has_usage else None,
        model_turns=model_turns,
    )


def _parse_hermes_telemetry(harness_dir: Path, task_id: str) -> HarnessTelemetry | None:
    telemetry_dir = harness_dir / "telemetry"
    sessions_path = telemetry_dir / "sessions.jsonl"
    spans_path = telemetry_dir / "otel-spans.jsonl"
    if not sessions_path.is_file() and not spans_path.is_file():
        return None

    events: list[TimelineEvent] = []
    model_turns = 0
    total_tokens = 0
    cached_tokens = 0
    has_usage = False

    if sessions_path.is_file():
        for idx, row in enumerate(read_jsonl_file(sessions_path)):
            role = str(row.get("role") or row.get("type") or "message")
            ts = str(row.get("timestamp") or row.get("ts") or "")
            text, tool_calls = _extract_content_text(row.get("content"))
            usage = row.get("usage") if isinstance(row.get("usage"), dict) else None
            if usage:
                has_usage = True
                total_tokens += int(usage.get("total_tokens") or 0)
                cached_tokens += int(usage.get("cached_tokens") or 0)
            if role == "assistant":
                model_turns += 1
            events.append(
                TimelineEvent(
                    id=f"hermes:session:{idx}",
                    timestamp=ts,
                    phase="model" if role == "assistant" else "harness",
                    source="harness",
                    task_id=task_id,
                    title=f"Hermes {role}" + (f" #{model_turns}" if role == "assistant" else ""),
                    status="ok",
                    summary=text[:280] if text else f"{len(tool_calls)} tool call(s)",
                    details={"role": role, "text": text[:8000], "tool_calls": tool_calls, "usage": usage},
                )
            )

    if spans_path.is_file():
        for idx, row in enumerate(read_jsonl_file(spans_path)):
            name = str(row.get("name") or "otel.span")
            ts = str(row.get("start_time") or row.get("timestamp") or "")
            dur = row.get("duration_ms")
            attrs = row.get("attributes") if isinstance(row.get("attributes"), dict) else {}
            tool_call_id = attrs.get("tool_call_id") or attrs.get("gen_ai.tool.call.id")
            phase = "model" if "llm" in name.lower() or "model" in name.lower() or "chat" in name.lower() else "harness"
            events.append(
                TimelineEvent(
                    id=f"hermes:otel:{idx}",
                    timestamp=ts,
                    phase=phase,
                    source="harness",
                    task_id=task_id,
                    title=f"OTel span: {name}",
                    status="error" if str(row.get("status") or "").lower() == "error" else "info",
                    duration_ms=float(dur) if isinstance(dur, (int, float)) else None,
                    tool_call_id=str(tool_call_id) if tool_call_id else None,
                    summary=f"Span {name}",
                    details={"attributes": attrs},
                )
            )

    return HarnessTelemetry(
        events=events,
        total_tokens=total_tokens if has_usage else None,
        cached_tokens=cached_tokens if has_usage else None,
        model_turns=model_turns,
    )


def parse_harness_telemetry(task_dir: Path, task_id: str) -> HarnessTelemetry:
    harness_dir = task_dir / "harness"
    if not harness_dir.is_dir():
        return HarnessTelemetry(events=[], total_tokens=None, cached_tokens=None, model_turns=0)

    hermes = _parse_hermes_telemetry(harness_dir, task_id)
    if hermes is not None:
        return hermes

    openclaw = _parse_openclaw_telemetry(harness_dir, task_id)
    if openclaw is not None:
        return openclaw

    return HarnessTelemetry(events=[], total_tokens=None, cached_tokens=None, model_turns=0)
