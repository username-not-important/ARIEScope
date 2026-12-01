"""Tests for incremental byte-offset SSE tailing and cursor resumption."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from app.services.tailer import RunTailState, collect_incremental_events, stream_run_sse


def test_incremental_tailer_handles_partial_writes_and_appends(tmp_path: Path) -> None:
    run_dir = tmp_path / "run-live"
    (run_dir / "task-1" / "bridge").mkdir(parents=True)
    log_path = run_dir / "aries.log"

    # Write a complete line plus a partial line without trailing newline
    line1 = json.dumps({"level": "info", "msg": "experiment run started", "time": "2026-12-01T00:00:00Z"})
    line2 = json.dumps({"level": "info", "msg": "task sandbox started", "time": "2026-12-01T00:00:01Z"})
    log_path.write_text(line1 + "\n" + line2[:20])

    state = RunTailState()
    first_batch = collect_incremental_events(run_dir, state)
    assert len(first_batch) == 1
    assert first_batch[0][1]["title"] == "experiment run started"

    # Finish writing line2
    with log_path.open("a") as fh:
        fh.write(line2[20:] + "\n")

    second_batch = collect_incremental_events(run_dir, state)
    assert len(second_batch) == 1
    assert second_batch[0][1]["title"] == "task sandbox started"

    # Third poll with no new bytes emits nothing
    assert collect_incremental_events(run_dir, state) == []


def test_sse_stream_resumes_after_cursor(tmp_path: Path) -> None:
    run_dir = tmp_path / "run-done"
    run_dir.mkdir()
    lines = [
        json.dumps({"level": "info", "msg": f"step {i}", "time": f"2026-12-01T00:00:0{i}Z"})
        for i in range(3)
    ]
    (run_dir / "aries.log").write_text("\n".join(lines) + "\n")
    (run_dir / "run-result.json").write_text(json.dumps({"run_id": "run-done", "name": "test", "tasks": []}))

    async def collect(after: int) -> list[str]:
        frames: list[str] = []
        async for chunk in stream_run_sse(
            run_dir, is_active_fn=lambda: False, after_event_id=after, poll_interval=0.01
        ):
            frames.append(chunk)
        return frames

    all_frames = asyncio.run(collect(0))
    assert len(all_frames) == 4  # 3 timeline events + 1 complete event

    resumed_frames = asyncio.run(collect(2))
    assert len(resumed_frames) == 2  # event id 3 + complete event id 4
    assert resumed_frames[0].startswith("id: 3\n")
    assert "event: complete" in resumed_frames[-1]

