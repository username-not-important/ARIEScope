"""API request and response schemas for the ARIES Research Dashboard."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class IsolationSummary(BaseModel):
    status: str = "unknown"
    harness_stopped: bool | None = None
    bridge_revoked: bool | None = None
    error: str | None = None


class ObserverSummary(BaseModel):
    status: str = "not_enabled"
    reason: str | None = None
    error: str | None = None
    sample_count: int = 0
    duration_ms: float | None = None
    schema_version: int | None = None
    substrates: list[str] = Field(default_factory=list)


class InfrastructureSummary(BaseModel):
    network_id: str | None = None
    network_name: str | None = None
    network_policy: str | None = None
    bridge_runtime_id: str | None = None
    bridge_runtime_name: str | None = None
    observer: ObserverSummary = Field(default_factory=ObserverSummary)
    cleanup_status: str = "unknown"
    cleanup_error: str | None = None
    startup_duration_ms: float | None = None
    cleanup_duration_ms: float | None = None


class TaskOutcomeSummary(BaseModel):
    task_id: str
    harness_status: str = "not_started"
    harness_duration_ms: float | None = None
    final_response: str | None = None
    isolation: IsolationSummary = Field(default_factory=IsolationSummary)
    evaluation_status: str = "not_run"
    verifier_status: str | None = None
    evaluation_duration_ms: float | None = None
    score: float | None = None
    reward: float | None = None
    cleanup_status: str = "unknown"
    observer: ObserverSummary = Field(default_factory=ObserverSummary)
    tool_call_count: int = 0
    tool_error_count: int = 0
    error: str | None = None


class RunSummary(BaseModel):
    run_id: str
    name: str
    status: str  # running | completed | failed | preflight_failed
    started_at: str | None = None
    finished_at: str | None = None
    duration_ms: float | None = None
    harness_type: str | None = None
    benchmark_type: str | None = None
    model_provider: str | None = None
    model_id: str | None = None
    bridge_type: str | None = None
    deployment_backend: str | None = None
    task_count: int = 0
    harness_succeeded_count: int = 0
    evaluation_passed_count: int = 0
    isolation_confirmed_count: int = 0
    cleanup_succeeded_count: int = 0
    tool_call_count: int = 0
    observer_status: str = "not_enabled"
    substrates: list[str] = Field(default_factory=list)
    live_validation_status: str | None = None
    live_validation_category: str | None = None
    is_active: bool = False
    error: str | None = None


class ArtifactRef(BaseModel):
    label: str
    relative_path: str
    category: str  # lifecycle | harness | bridge | monitor | evaluation | sandbox | infrastructure
    sensitive: bool = False
    size_bytes: int | None = None


class VerifierCheck(BaseModel):
    name: str
    status: str  # passed | failed | skipped | other
    duration_ms: float | None = None
    message: str | None = None
    trace: str | None = None


class EvaluationDetail(BaseModel):
    status: str
    verifier_status: str | None = None
    score: float | None = None
    reward: float | None = None
    duration_ms: float | None = None
    checks: list[VerifierCheck] = Field(default_factory=list)
    stdout_preview: str | None = None
    stderr_preview: str | None = None


class RunDetail(BaseModel):
    summary: RunSummary
    live_validation: dict[str, Any] | None = None
    infrastructure: InfrastructureSummary | None = None
    tasks: list[TaskOutcomeSummary] = Field(default_factory=list)
    artifacts: list[ArtifactRef] = Field(default_factory=list)
    phoenix_url: str | None = None


class TimelineEvent(BaseModel):
    id: str
    timestamp: str
    elapsed_ms: float | None = None
    phase: str  # preflight | infrastructure | sandbox | harness | tool | model | evaluation | cleanup | error
    source: str  # aries.log | bridge | harness | evaluation
    task_id: str | None = None
    title: str
    status: str = "info"  # info | ok | warn | error
    duration_ms: float | None = None
    tool_call_id: str | None = None
    correlation_mode: str | None = None  # exact | inferred
    summary: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class GPUReadingOut(BaseModel):
    index: int
    uuid: str
    utilization_percent: float | None = None
    memory_utilization_percent: float | None = None
    memory_usage_bytes: int | None = None
    memory_total_bytes: int | None = None
    power_watts: float | None = None
    temperature_celsius: float | None = None


class ResourcePoint(BaseModel):
    sequence: int
    second: int
    time: str
    component: str
    substrate: str | None = None
    runtime_id: str
    runtime_name: str
    is_cpu_baseline: bool = False
    cpu_percent: float | None = None
    cpu_usage_nanoseconds: int | None = None
    memory_usage_bytes: int | None = None
    memory_limit_bytes: int | None = None
    gpu: GPUReadingOut | None = None


class ComponentResourceStats(BaseModel):
    component: str
    substrate: str | None = None
    runtime_id: str
    runtime_name: str
    sample_count: int
    first_second: int | None = None
    last_second: int | None = None
    peak_cpu_percent: float | None = None
    avg_cpu_percent: float | None = None
    peak_memory_bytes: int | None = None
    memory_limit_bytes: int | None = None
    peak_gpu_utilization_percent: float | None = None
    peak_gpu_memory_bytes: int | None = None


class ResourceSeriesResponse(BaseModel):
    scope: str
    status: str
    reason: str | None = None
    error: str | None = None
    schema_version: int | None = None
    interval_ms: int | None = None
    substrates: list[str] = Field(default_factory=list)
    components: list[ComponentResourceStats] = Field(default_factory=list)
    points: list[ResourcePoint] = Field(default_factory=list)


class ProfileDescriptor(BaseModel):
    id: str
    name: str
    relative_path: str
    source: str  # profiles | cache
    harness_type: str | None = None
    benchmark_type: str | None = None
    tasks: list[str] = Field(default_factory=list)
    bridge_type: str | None = None
    deployment_backend: str | None = None
    runtime_backend: str | None = None
    runtime_mode: str | None = None
    model_id: str | None = None
    model_base_url: str | None = None
    api_key_env: str | None = None
    api_key_configured: bool = False
    api_key_source: str | None = None  # env | settings_db | null
    may_incur_charges: bool = False
    charge_note: str
    description: str


class LaunchRunRequest(BaseModel):
    profile_id: str
    llm_setting_id: str | None = None
    run_name: str | None = None
    harness_type: str | None = None
    benchmark_type: str | None = None
    tasks: list[str] | None = None
    model_id: str | None = None
    model_base_url: str | None = None
    api_key_env: str | None = None
    api_key_value: str | None = None  # Never persisted to profiles, DB, or logs.
    concurrency: int | None = Field(default=None, ge=1, le=32)


class LLMSettingOut(BaseModel):
    id: str
    name: str
    base_url: str
    api_key_env: str
    default_model: str | None = None
    has_api_key: bool = False
    api_key_masked: str | None = None
    is_default: bool = False
    updated_at: str | None = None


class LLMSettingUpsertRequest(BaseModel):
    name: str
    base_url: str
    api_key_env: str
    default_model: str | None = None
    api_key: str | None = None
    clear_api_key: bool = False
    is_default: bool = False


class LLMTestRequest(BaseModel):
    base_url: str
    api_key: str | None = None
    default_model: str | None = None
    setting_id: str | None = None


class LLMTestResponse(BaseModel):
    ok: bool
    category: str
    status_code: int | None = None
    latency_ms: float
    model_count: int = 0
    model_found: bool | None = None
    detail: str


class LaunchRunResponse(BaseModel):
    job_id: str
    run_id: str | None = None
    status: str
    profile_name: str
    command_preview: str
    may_incur_charges: bool
    charge_note: str


class ActiveJobStatus(BaseModel):
    job_id: str
    run_id: str | None = None
    profile_name: str
    status: str  # starting | running | completed | failed | stopped
    started_at: str
    finished_at: str | None = None
    exit_code: int | None = None
    output_tail: list[str] = Field(default_factory=list)
    error: str | None = None


class RunComparisonEntry(BaseModel):
    summary: RunSummary
    tasks: list[TaskOutcomeSummary] = Field(default_factory=list)
    component_resources: list[ComponentResourceStats] = Field(default_factory=list)
    phase_durations_ms: dict[str, float] = Field(default_factory=dict)
    total_tokens: int | None = None
    cached_tokens: int | None = None


class RunComparisonResponse(BaseModel):
    runs: list[RunComparisonEntry] = Field(default_factory=list)


class ReindexResponse(BaseModel):
    indexed_runs: int
    indexed_tasks: int
    runs_dir: str


class RunActionResponse(BaseModel):
    run_id: str
    action: str  # archived | deleted
    detail: str


