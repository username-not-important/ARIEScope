"""Endpoints for profile discovery, experiment launching, and active job control."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from app.models.schemas import (
    ActiveJobStatus,
    LaunchRunRequest,
    LaunchRunResponse,
    ProfileDescriptor,
)

router = APIRouter(prefix="/api", tags=["execution"])


@router.get("/profiles", response_model=list[ProfileDescriptor])
def list_profiles(request: Request) -> list[ProfileDescriptor]:
    catalog = request.app.state.catalog
    return catalog.list_profiles()


@router.get("/jobs", response_model=list[ActiveJobStatus])
def list_jobs(request: Request) -> list[ActiveJobStatus]:
    launcher = request.app.state.launcher
    return launcher.list_jobs()


@router.get("/jobs/{job_id}", response_model=ActiveJobStatus)
def get_job(request: Request, job_id: str) -> ActiveJobStatus:
    launcher = request.app.state.launcher
    status = launcher.get_job(job_id)
    if status is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return status


@router.post("/jobs/launch", response_model=LaunchRunResponse)
def launch_run(request: Request, payload: LaunchRunRequest) -> LaunchRunResponse:
    launcher = request.app.state.launcher
    try:
        return launcher.launch(payload)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/jobs/{job_or_run_id}/stop", response_model=ActiveJobStatus)
def stop_run(request: Request, job_or_run_id: str) -> ActiveJobStatus:
    launcher = request.app.state.launcher
    try:
        return launcher.stop(job_or_run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

