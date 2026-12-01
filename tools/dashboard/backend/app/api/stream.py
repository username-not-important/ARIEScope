"""Server-Sent Events endpoint for realtime run inspection with cursor resumption."""

from __future__ import annotations

import contextlib
import logging

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.services.tailer import stream_run_sse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/runs", tags=["stream"])


@router.get("/{run_id}/stream")
async def stream_run(
    request: Request,
    run_id: str,
    after: int = Query(default=0, ge=0),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
) -> StreamingResponse:
    settings = request.app.state.settings
    launcher = request.app.state.launcher
    indexer = request.app.state.indexer
    run_dir = settings.runs_dir / run_id
    if not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")

    resume_after = after
    if last_event_id:
        with contextlib.suppress(ValueError):
            resume_after = max(resume_after, int(last_event_id))

    def is_active() -> bool:
        return run_id in launcher.active_run_ids()

    def on_complete() -> None:
        try:
            indexer.index_single_run(run_id, active_run_ids=launcher.active_run_ids())
        except Exception:  # noqa: BLE001
            logger.exception("Failed to reindex run %s after SSE completion", run_id)

    generator = stream_run_sse(
        run_dir,
        is_active_fn=is_active,
        after_event_id=resume_after,
        poll_interval=settings.tail_poll_interval_seconds,
        on_complete_fn=on_complete,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
