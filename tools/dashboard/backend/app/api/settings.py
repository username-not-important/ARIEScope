"""API endpoints for persisted LLM Base URL and encrypted API key settings."""

from __future__ import annotations

import time

import httpx
from fastapi import APIRouter, HTTPException, Request

from app.models.schemas import (
    LLMSettingOut,
    LLMSettingUpsertRequest,
    LLMTestRequest,
    LLMTestResponse,
)

router = APIRouter(prefix="/api/settings", tags=["settings"])


def _run_llm_connectivity_test(
    *,
    base_url: str,
    api_key: str | None,
    default_model: str | None,
) -> LLMTestResponse:
    cleaned_url = base_url.strip().rstrip("/")
    if not cleaned_url.startswith(("http://", "https://")):
        return LLMTestResponse(
            ok=False,
            category="configuration_invalid",
            latency_ms=0.0,
            detail="Base URL must start with http:// or https://",
        )
    if not api_key or not api_key.strip():
        return LLMTestResponse(
            ok=False,
            category="credential_missing",
            latency_ms=0.0,
            detail="No API key provided or stored for this endpoint.",
        )

    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Accept": "application/json",
    }
    t0 = time.monotonic()
    try:
        resp = httpx.get(f"{cleaned_url}/models", headers=headers, timeout=10.0)
    except httpx.TimeoutException:
        return LLMTestResponse(
            ok=False,
            category="timeout",
            latency_ms=round((time.monotonic() - t0) * 1000.0, 1),
            detail=f"Timed out connecting to {cleaned_url}/models after 10s.",
        )
    except httpx.HTTPError as exc:
        return LLMTestResponse(
            ok=False,
            category="transport_error",
            latency_ms=round((time.monotonic() - t0) * 1000.0, 1),
            detail=f"Transport error reaching {cleaned_url}/models: {type(exc).__name__}",
        )

    latency_ms = round((time.monotonic() - t0) * 1000.0, 1)
    if resp.status_code == 401:
        return LLMTestResponse(
            ok=False,
            category="unauthorized",
            status_code=401,
            latency_ms=latency_ms,
            detail="API key rejected (HTTP 401 Unauthorized).",
        )
    if resp.status_code == 403:
        return LLMTestResponse(
            ok=False,
            category="forbidden",
            status_code=403,
            latency_ms=latency_ms,
            detail="Access forbidden (HTTP 403 Forbidden).",
        )
    if resp.status_code < 200 or resp.status_code >= 300:
        return LLMTestResponse(
            ok=False,
            category="http_error",
            status_code=resp.status_code,
            latency_ms=latency_ms,
            detail=f"Endpoint returned HTTP {resp.status_code}.",
        )

    try:
        payload = resp.json()
        raw_models = payload.get("data", []) if isinstance(payload, dict) else []
        model_ids = [str(m.get("id")) for m in raw_models if isinstance(m, dict) and m.get("id")]
    except Exception:  # noqa: BLE001
        return LLMTestResponse(
            ok=False,
            category="malformed_response",
            status_code=resp.status_code,
            latency_ms=latency_ms,
            detail="Endpoint returned non-JSON or unexpected /models payload.",
        )

    target_model = default_model.strip() if default_model and default_model.strip() else None
    model_found = (target_model in model_ids) if target_model else None
    if target_model and not model_found:
        return LLMTestResponse(
            ok=False,
            category="model_missing",
            status_code=resp.status_code,
            latency_ms=latency_ms,
            model_count=len(model_ids),
            model_found=False,
            detail=f"Connected ({len(model_ids)} models), but model '{target_model}' was not found in /models.",
        )

    return LLMTestResponse(
        ok=True,
        category="model_confirmed",
        status_code=resp.status_code,
        latency_ms=latency_ms,
        model_count=len(model_ids),
        model_found=model_found,
        detail=(
            f"Confirmed '{target_model}' among {len(model_ids)} model(s) in {latency_ms} ms."
            if target_model
            else f"Connected to {cleaned_url} ({len(model_ids)} models) in {latency_ms} ms."
        ),
    )


@router.get("/llm", response_model=list[LLMSettingOut])
def list_llm_settings(request: Request) -> list[LLMSettingOut]:
    repo = request.app.state.settings_repo
    return repo.list_llm_settings()


@router.post("/llm", response_model=LLMSettingOut)
def create_or_upsert_llm_setting(
    request: Request,
    payload: LLMSettingUpsertRequest,
) -> LLMSettingOut:
    repo = request.app.state.settings_repo
    try:
        return repo.upsert_llm_setting(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/llm/{setting_id}", response_model=LLMSettingOut)
def update_llm_setting(
    request: Request,
    setting_id: str,
    payload: LLMSettingUpsertRequest,
) -> LLMSettingOut:
    repo = request.app.state.settings_repo
    try:
        return repo.upsert_llm_setting(payload, setting_id=setting_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/llm/{setting_id}/default", response_model=LLMSettingOut)
def set_default_llm_setting(request: Request, setting_id: str) -> LLMSettingOut:
    repo = request.app.state.settings_repo
    try:
        return repo.set_default(setting_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.delete("/llm/{setting_id}")
def delete_llm_setting(request: Request, setting_id: str) -> dict[str, object]:
    repo = request.app.state.settings_repo
    deleted = repo.delete_llm_setting(setting_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"LLM setting not found: {setting_id}")
    return {"id": setting_id, "deleted": True}


@router.post("/llm/test", response_model=LLMTestResponse)
def test_llm_payload(request: Request, payload: LLMTestRequest) -> LLMTestResponse:
    repo = request.app.state.settings_repo
    api_key = payload.api_key
    if (not api_key or not api_key.strip()) and payload.setting_id:
        resolved = repo.resolve_for_launch(setting_id=payload.setting_id)
        if resolved:
            api_key = resolved.api_key
    return _run_llm_connectivity_test(
        base_url=payload.base_url,
        api_key=api_key,
        default_model=payload.default_model,
    )


@router.post("/llm/{setting_id}/test", response_model=LLMTestResponse)
def test_saved_llm_setting(request: Request, setting_id: str) -> LLMTestResponse:
    repo = request.app.state.settings_repo
    resolved = repo.resolve_for_launch(setting_id=setting_id)
    if resolved is None:
        raise HTTPException(status_code=404, detail=f"LLM setting not found: {setting_id}")
    return _run_llm_connectivity_test(
        base_url=resolved.base_url,
        api_key=resolved.api_key,
        default_model=resolved.default_model,
    )

