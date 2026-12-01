export interface IsolationSummary {
  status: string;
  harness_stopped: boolean | null;
  bridge_revoked: boolean | null;
  error: string | null;
}

export interface ObserverSummary {
  status: string;
  reason: string | null;
  error: string | null;
  sample_count: number;
  duration_ms: number | null;
  schema_version: number | null;
  substrates: string[];
}

export interface InfrastructureSummary {
  network_id: string | null;
  network_name: string | null;
  network_policy: string | null;
  bridge_runtime_id: string | null;
  bridge_runtime_name: string | null;
  observer: ObserverSummary;
  cleanup_status: string;
  cleanup_error: string | null;
  startup_duration_ms: number | null;
  cleanup_duration_ms: number | null;
}

export interface TaskOutcomeSummary {
  task_id: string;
  harness_status: string;
  harness_duration_ms: number | null;
  final_response: string | null;
  isolation: IsolationSummary;
  evaluation_status: string;
  verifier_status: string | null;
  evaluation_duration_ms: number | null;
  score: number | null;
  reward: number | null;
  cleanup_status: string;
  observer: ObserverSummary;
  tool_call_count: number;
  tool_error_count: number;
  error: string | null;
}

export interface RunSummary {
  run_id: string;
  name: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  duration_ms: number | null;
  harness_type: string | null;
  benchmark_type: string | null;
  model_provider: string | null;
  model_id: string | null;
  bridge_type: string | null;
  deployment_backend: string | null;
  task_count: number;
  harness_succeeded_count: number;
  evaluation_passed_count: number;
  isolation_confirmed_count: number;
  cleanup_succeeded_count: number;
  tool_call_count: number;
  observer_status: string;
  substrates: string[];
  live_validation_status: string | null;
  live_validation_category: string | null;
  is_active: boolean;
  error: string | null;
}

export interface ArtifactRef {
  label: string;
  relative_path: string;
  category: string;
  sensitive: boolean;
  size_bytes: number | null;
}

export interface VerifierCheck {
  name: string;
  status: string;
  duration_ms: number | null;
  message: string | null;
  trace: string | null;
}

export interface EvaluationDetail {
  status: string;
  verifier_status: string | null;
  score: number | null;
  reward: number | null;
  duration_ms: number | null;
  checks: VerifierCheck[];
  stdout_preview: string | null;
  stderr_preview: string | null;
}

export interface RunDetail {
  summary: RunSummary;
  live_validation: Record<string, unknown> | null;
  infrastructure: InfrastructureSummary | null;
  tasks: TaskOutcomeSummary[];
  artifacts: ArtifactRef[];
  phoenix_url: string | null;
}

export interface TimelineEvent {
  id: string;
  timestamp: string;
  elapsed_ms: number | null;
  phase: string;
  source: string;
  task_id: string | null;
  title: string;
  status: string;
  duration_ms: number | null;
  tool_call_id: string | null;
  correlation_mode: string | null;
  summary: string | null;
  details: Record<string, unknown>;
}

export interface GPUReadingOut {
  index: number;
  uuid: string;
  utilization_percent: number | null;
  memory_utilization_percent: number | null;
  memory_usage_bytes: number | null;
  memory_total_bytes: number | null;
  power_watts: number | null;
  temperature_celsius: number | null;
}

export interface ResourcePoint {
  sequence: number;
  second: number;
  time: string;
  component: string;
  substrate: string | null;
  runtime_id: string;
  runtime_name: string;
  is_cpu_baseline: boolean;
  cpu_percent: number | null;
  cpu_usage_nanoseconds: number | null;
  memory_usage_bytes: number | null;
  memory_limit_bytes: number | null;
  gpu: GPUReadingOut | null;
}

export interface ComponentResourceStats {
  component: string;
  substrate: string | null;
  runtime_id: string;
  runtime_name: string;
  sample_count: number;
  first_second: number | null;
  last_second: number | null;
  peak_cpu_percent: number | null;
  avg_cpu_percent: number | null;
  peak_memory_bytes: number | null;
  memory_limit_bytes: number | null;
  peak_gpu_utilization_percent: number | null;
  peak_gpu_memory_bytes: number | null;
}

export interface ResourceSeriesResponse {
  scope: string;
  status: string;
  reason: string | null;
  error: string | null;
  schema_version: number | null;
  interval_ms: number | null;
  substrates: string[];
  components: ComponentResourceStats[];
  points: ResourcePoint[];
}

export interface ProfileDescriptor {
  id: string;
  name: string;
  relative_path: string;
  source: string;
  harness_type: string | null;
  benchmark_type: string | null;
  tasks: string[];
  bridge_type: string | null;
  deployment_backend: string | null;
  runtime_backend: string | null;
  runtime_mode: string | null;
  model_id: string | null;
  model_base_url: string | null;
  api_key_env: string | null;
  api_key_configured: boolean;
  api_key_source: string | null;
  may_incur_charges: boolean;
  charge_note: string;
  description: string;
}

export interface LaunchRunRequest {
  profile_id: string;
  llm_setting_id?: string;
  run_name?: string;
  harness_type?: string;
  benchmark_type?: string;
  tasks?: string[];
  model_id?: string;
  model_base_url?: string;
  api_key_env?: string;
  api_key_value?: string;
  concurrency?: number;
}

export interface LLMSetting {
  id: string;
  name: string;
  base_url: string;
  api_key_env: string;
  default_model: string | null;
  has_api_key: boolean;
  api_key_masked: string | null;
  is_default: boolean;
  updated_at: string | null;
}

export interface LLMSettingUpsert {
  name: string;
  base_url: string;
  api_key_env: string;
  default_model?: string;
  api_key?: string;
  clear_api_key?: boolean;
  is_default?: boolean;
}

export interface LLMTestRequest {
  base_url: string;
  api_key?: string;
  default_model?: string;
  setting_id?: string;
}

export interface LLMTestResponse {
  ok: boolean;
  category: string;
  status_code: number | null;
  latency_ms: number;
  model_count: number;
  model_found: boolean | null;
  detail: string;
}

export interface LaunchRunResponse {
  job_id: string;
  run_id: string | null;
  status: string;
  profile_name: string;
  command_preview: string;
  may_incur_charges: boolean;
  charge_note: string;
}

export interface ActiveJobStatus {
  job_id: string;
  run_id: string | null;
  profile_name: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  exit_code: number | null;
  output_tail: string[];
  error: string | null;
}

export interface RunComparisonEntry {
  summary: RunSummary;
  tasks: TaskOutcomeSummary[];
  component_resources: ComponentResourceStats[];
  phase_durations_ms: Record<string, number>;
  total_tokens: number | null;
  cached_tokens: number | null;
}

export interface RunComparisonResponse {
  runs: RunComparisonEntry[];
}

export interface ArtifactContentResponse {
  run_id: string;
  relative_path: string;
  sensitive: boolean;
  size_bytes: number;
  content: string;
}

