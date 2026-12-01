"""Incremental byte-offset SSE tailer for realtime ARIES run inspection."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.parsers.artifacts import discover_task_dirs, read_json_file
from app.parsers.resources import parse_resource_row
from app.parsers.timeline import classify_aries_log_event, classify_tool_call_event


@dataclass
class FileTailCursor:
    """Tracks incremental read state for one append-only JSONL file."""

    byte_offset: int = 0
    line_index: int = 0
    partial_buffer: bytes = b""


@dataclass
class RunTailState:
    cursors: dict[str, FileTailCursor] = field(default_factory=dict)
    seen_runtimes: dict[str, set[tuple[str, str]]] = field(default_factory=dict)
    event_seq: int = 0

    def read_new_records(self, key: str, path: Path) -> list[tuple[int, dict[str, Any]]]:
        """Read only complete newly-appended JSON lines since the last byte offset."""
        if not path.is_file():
            return []
        cursor = self.cursors.setdefault(key, FileTailCursor())
        try:
            file_size = path.stat().st_size
            if file_size < cursor.byte_offset:
                cursor.byte_offset = 0
                cursor.partial_buffer = b""
            if file_size == cursor.byte_offset:
                return []
            with path.open("rb") as handle:
                handle.seek(cursor.byte_offset)
                chunk = handle.read()
                cursor.byte_offset += len(chunk)
        except OSError:
            return []

        buf = cursor.partial_buffer + chunk
        lines = buf.split(b"\n")
        # Keep trailing incomplete line in buffer until newline arrives
        cursor.partial_buffer = lines.pop() if lines else b""

        records: list[tuple[int, dict[str, Any]]] = []
        for raw in lines:
            text = raw.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                idx = cursor.line_index
                cursor.line_index += 1
                records.append((idx, parsed))
        return records


def format_sse(event_name: str, payload: dict[str, Any], event_id: int) -> str:
    body = json.dumps(payload, separators=(",", ":"))
    return f"id: {event_id}\nevent: {event_name}\ndata: {body}\n\n"


def collect_incremental_events(
    run_dir: Path,
    state: RunTailState,
) -> list[tuple[str, dict[str, Any]]]:
    """Read newly appended lifecycle, tool-call, and resource records across a run directory."""
    emitted: list[tuple[str, dict[str, Any]]] = []

    # 1. aries.log
    for idx, row in state.read_new_records("aries.log", run_dir / "aries.log"):
        ev = classify_aries_log_event(row, idx)
        emitted.append(("timeline", ev.model_dump()))

    # 2. Shared bridge monitor resources
    infra_mon_dir = run_dir / "infrastructure" / "bridge" / "monitor"
    infra_idx = read_json_file(infra_mon_dir / "index.json")
    infra_schema = infra_idx.get("schema_version") if isinstance(infra_idx, dict) else None
    infra_seen = state.seen_runtimes.setdefault("infra", set())
    for _, row in state.read_new_records("infra:resources", infra_mon_dir / "resources.jsonl"):
        pt = parse_resource_row(row, infra_schema, infra_seen)
        emitted.append(("resource", {"scope": "run", "task_id": None, "point": pt.model_dump()}))

    # 3. Per-task bridge tool calls & monitor resources
    for tdir in discover_task_dirs(run_dir):
        tid = tdir.name
        for _, row in state.read_new_records(f"tool:{tid}", tdir / "bridge" / "tool-calls.jsonl"):
            ev = classify_tool_call_event(row, tid)
            emitted.append(("timeline", ev.model_dump()))

        mon_dir = tdir / "monitor"
        idx_data = read_json_file(mon_dir / "index.json")
        schema_ver = idx_data.get("schema_version") if isinstance(idx_data, dict) else None
        task_seen = state.seen_runtimes.setdefault(f"task:{tid}", set())
        for _, row in state.read_new_records(f"res:{tid}", mon_dir / "resources.jsonl"):
            pt = parse_resource_row(row, schema_ver, task_seen)
            emitted.append(("resource", {"scope": "task", "task_id": tid, "point": pt.model_dump()}))

    return emitted


async def stream_run_sse(
    run_dir: Path,
    *,
    is_active_fn: Any,
    after_event_id: int = 0,
    poll_interval: float = 0.35,
    on_complete_fn: Any | None = None,
) -> AsyncIterator[str]:
    """Yield SSE frames for a run with cursor/offset resumption via Last-Event-ID."""
    state = RunTailState()
    idle_ticks_after_finish = 0
    heartbeat_ticks = 0

    while True:
        batch = collect_incremental_events(run_dir, state)
        for event_name, payload in batch:
            state.event_seq += 1
            if state.event_seq <= after_event_id:
                continue
            yield format_sse(event_name, payload, state.event_seq)

        still_running = bool(is_active_fn())
        run_finished_on_disk = (run_dir / "run-result.json").is_file()

        if not still_running and (run_finished_on_disk or idle_ticks_after_finish >= 2):
            if on_complete_fn is not None:
                on_complete_fn()
            state.event_seq += 1
            if state.event_seq > after_event_id:
                yield format_sse(
                    "complete",
                    {"run_id": run_dir.name, "has_result": run_finished_on_disk},
                    state.event_seq,
                )
            return

        if not still_running:
            idle_ticks_after_finish += 1

        heartbeat_ticks += 1
        if heartbeat_ticks >= 20:
            heartbeat_ticks = 0
            yield ": keepalive\n\n"

        await asyncio.sleep(poll_interval)

