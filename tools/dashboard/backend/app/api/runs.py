"""Endpoints for browsing, inspecting, comparing, and reindexing ARIES runs."""

from __future__ import annotations

import shutil

from fastapi import APIRouter, HTTPException, Query, Request

from app.models.schemas import (
    EvaluationDetail,
    ReindexResponse,
    ResourceSeriesResponse,
    RunActionResponse,
    RunComparisonEntry,
    RunComparisonResponse,
    RunDetail,
    RunSummary,
    TimelineEvent,
)
from app.parsers.artifacts import (
    MAX_ARTIFACT_READ_BYTES,
    discover_task_dirs,
    is_sensitive_artifact,
    parse_evaluation_detail,
    read_json_file,
    read_text_preview,
    safe_resolve_under,
)
from app.parsers.harness import parse_harness_telemetry
from app.parsers.resources import load_monitor_series
from app.parsers.timeline import build_run_timeline, compute_phase_durations_ms

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("", response_model=list[RunSummary])
def list_runs(
    request: Request,
    status: str | None = Query(default=None),
    harness: str | None = Query(default=None),
    model: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[RunSummary]:
    repo = request.app.state.repo
    launcher = request.app.state.launcher
    active_ids = launcher.active_run_ids()
    items = repo.list_runs(status=status, harness=harness, model=model, search=search, limit=limit)
    for item in items:
        item.is_active = item.run_id in active_ids
        if item.is_active:
            item.status = "running"
    return items


@router.post("/reindex", response_model=ReindexResponse)
def reindex_runs(request: Request) -> ReindexResponse:
    indexer = request.app.state.indexer
    launcher = request.app.state.launcher
    return indexer.reindex_all(active_run_ids=launcher.active_run_ids())


@router.get("/compare", response_model=RunComparisonResponse)
def compare_runs(
    request: Request,
    run_ids: list[str] = Query(..., description="Two or more run IDs to compare"),
) -> RunComparisonResponse:
    settings = request.app.state.settings
    indexer = request.app.state.indexer
    launcher = request.app.state.launcher
    active_ids = launcher.active_run_ids()

    entries: list[RunComparisonEntry] = []
    for rid in run_ids[:8]:
        detail = indexer.index_single_run(rid, active_run_ids=active_ids)
        if detail is None:
            raise HTTPException(status_code=404, detail=f"Run not found: {rid}")
        run_dir = settings.runs_dir / rid

        comp_stats = []
        infra_series = load_monitor_series(run_dir / "infrastructure" / "bridge" / "monitor", default_scope="run")
        comp_stats.extend(infra_series.components)

        total_tokens = 0
        cached_tokens = 0
        has_tokens = False
        for tdir in discover_task_dirs(run_dir):
            series = load_monitor_series(tdir / "monitor", default_scope="task")
            comp_stats.extend(series.components)
            ht = parse_harness_telemetry(tdir, tdir.name)
            if ht.total_tokens is not None:
                has_tokens = True
                total_tokens += ht.total_tokens
            if ht.cached_tokens is not None:
                cached_tokens += ht.cached_tokens

        entries.append(
            RunComparisonEntry(
                summary=detail.summary,
                tasks=detail.tasks,
                component_resources=comp_stats,
                phase_durations_ms=compute_phase_durations_ms(run_dir),
                total_tokens=total_tokens if has_tokens else None,
                cached_tokens=cached_tokens if has_tokens else None,
            )
        )
    return RunComparisonResponse(runs=entries)


@router.get("/{run_id}", response_model=RunDetail)
def get_run(request: Request, run_id: str) -> RunDetail:
    indexer = request.app.state.indexer
    launcher = request.app.state.launcher
    detail = indexer.index_single_run(run_id, active_run_ids=launcher.active_run_ids())
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    return detail


@router.get("/{run_id}/timeline", response_model=list[TimelineEvent])
def get_run_timeline(
    request: Request,
    run_id: str,
    task_id: str | None = Query(default=None),
    category: list[str] | None = Query(default=None),
) -> list[TimelineEvent]:
    settings = request.app.state.settings
    run_dir = settings.runs_dir / run_id
    if not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    cats = set(category) if category else None
    return build_run_timeline(run_dir, task_id=task_id, categories=cats)


@router.get("/{run_id}/phases", response_model=dict[str, float])
def get_run_phase_durations(request: Request, run_id: str) -> dict[str, float]:
    settings = request.app.state.settings
    run_dir = settings.runs_dir / run_id
    if not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    return compute_phase_durations_ms(run_dir)


@router.get("/{run_id}/resources", response_model=ResourceSeriesResponse)
def get_run_resources(
    request: Request,
    run_id: str,
    task_id: str | None = Query(default=None),
    scope: str = Query(default="task", pattern="^(task|run)$"),
) -> ResourceSeriesResponse:
    settings = request.app.state.settings
    run_dir = settings.runs_dir / run_id
    if not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")

    if scope == "run":
        return load_monitor_series(run_dir / "infrastructure" / "bridge" / "monitor", default_scope="run")

    if task_id:
        tdir = safe_resolve_under(run_dir, task_id)
        if not tdir.is_dir():
            raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")
        return load_monitor_series(tdir / "monitor", default_scope="task")

    task_dirs = discover_task_dirs(run_dir)
    if not task_dirs:
        return ResourceSeriesResponse(
            scope="task",
            status="not_enabled",
            reason="No task directories found for this run.",
        )
    return load_monitor_series(task_dirs[0] / "monitor", default_scope="task")


@router.get("/{run_id}/tasks/{task_id}/evaluation", response_model=EvaluationDetail)
def get_task_evaluation(request: Request, run_id: str, task_id: str) -> EvaluationDetail:
    settings = request.app.state.settings
    run_dir = settings.runs_dir / run_id
    if not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    try:
        tdir = safe_resolve_under(run_dir, task_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not tdir.is_dir():
        raise HTTPException(status_code=404, detail=f"Task not found: {task_id}")

    eval_block = None
    rr = read_json_file(run_dir / "run-result.json")
    if isinstance(rr, dict):
        for t in rr.get("tasks") or []:
            if isinstance(t, dict) and t.get("task_id") == task_id:
                eval_block = t.get("evaluation")
                break
    return parse_evaluation_detail(tdir, eval_block if isinstance(eval_block, dict) else None)


@router.get("/{run_id}/artifacts/{artifact_path:path}")
def get_artifact_content(
    request: Request,
    run_id: str,
    artifact_path: str,
    confirm_sensitive: bool = Query(default=False),
) -> dict[str, object]:
    settings = request.app.state.settings
    run_dir = settings.runs_dir / run_id
    if not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")

    try:
        target = safe_resolve_under(run_dir, artifact_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Artifact not found: {artifact_path}")

    sensitive = is_sensitive_artifact(artifact_path)
    if sensitive and not confirm_sensitive:
        raise HTTPException(
            status_code=403,
            detail="Raw bridge payload log is gated; pass confirm_sensitive=true to inspect.",
        )

    content = read_text_preview(target, max_bytes=MAX_ARTIFACT_READ_BYTES)
    return {
        "run_id": run_id,
        "relative_path": artifact_path,
        "sensitive": sensitive,
        "size_bytes": target.stat().st_size,
        "content": content or "",
    }


@router.post("/{run_id}/archive", response_model=RunActionResponse)
def archive_run(request: Request, run_id: str) -> RunActionResponse:
    settings = request.app.state.settings
    launcher = request.app.state.launcher
    repo = request.app.state.repo
    if run_id in launcher.active_run_ids():
        raise HTTPException(status_code=409, detail="Cannot archive an active run; stop it first.")

    try:
        run_dir = safe_resolve_under(settings.runs_dir, run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not run_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")

    archive_root = settings.runs_dir / ".archived"
    archive_root.mkdir(parents=True, exist_ok=True)
    dest = archive_root / run_dir.name
    if dest.exists():
        shutil.rmtree(dest)
    shutil.move(str(run_dir), str(dest))
    repo.delete_run(run_id)
    return RunActionResponse(
        run_id=run_id,
        action="archived",
        detail=f"Moved to runs/.archived/{run_dir.name} and removed from active index.",
    )


@router.delete("/{run_id}", response_model=RunActionResponse)
def delete_run(request: Request, run_id: str) -> RunActionResponse:
    settings = request.app.state.settings
    launcher = request.app.state.launcher
    repo = request.app.state.repo
    if run_id in launcher.active_run_ids():
        raise HTTPException(status_code=409, detail="Cannot delete an active run; stop it first.")

    try:
        run_dir = safe_resolve_under(settings.runs_dir, run_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if run_dir.is_dir():
        shutil.rmtree(run_dir)
    deleted = repo.delete_run(run_id)
    if deleted == 0 and not run_dir.exists():
        raise HTTPException(status_code=404, detail=f"Run not found: {run_id}")
    return RunActionResponse(
        run_id=run_id,
        action="deleted",
        detail=f"Permanently deleted {run_id} from runs/ and Postgres index.",
    )

