import type {
  ActiveJobStatus,
  ArtifactContentResponse,
  EvaluationDetail,
  LaunchRunRequest,
  LaunchRunResponse,
  LLMSetting,
  LLMSettingUpsert,
  LLMTestRequest,
  LLMTestResponse,
  ProfileDescriptor,
  ResourcePoint,
  ResourceSeriesResponse,
  RunComparisonResponse,
  RunDetail,
  RunSummary,
  TimelineEvent,
} from "../types/api";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(url, init);
  if (!resp.ok) {
    let message = `Request failed (${resp.status})`;
    try {
      const body = (await resp.json()) as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // keep status message
    }
    throw new Error(message);
  }
  return (await resp.json()) as T;
}

export const apiClient = {
  listRuns(params?: { status?: string; harness?: string; model?: string; search?: string }): Promise<RunSummary[]> {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.harness) query.set("harness", params.harness);
    if (params?.model) query.set("model", params.model);
    if (params?.search) query.set("search", params.search);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return fetchJson<RunSummary[]>(`/api/runs${suffix}`);
  },

  reindexRuns(): Promise<{ indexed_runs: number; indexed_tasks: number; runs_dir: string }> {
    return fetchJson("/api/runs/reindex", { method: "POST" });
  },

  getRun(runId: string): Promise<RunDetail> {
    return fetchJson<RunDetail>(`/api/runs/${encodeURIComponent(runId)}`);
  },

  getTimeline(runId: string, taskId?: string, categories?: string[]): Promise<TimelineEvent[]> {
    const query = new URLSearchParams();
    if (taskId) query.set("task_id", taskId);
    for (const c of categories ?? []) query.append("category", c);
    const suffix = query.toString() ? `?${query.toString()}` : "";
    return fetchJson<TimelineEvent[]>(`/api/runs/${encodeURIComponent(runId)}/timeline${suffix}`);
  },

  getPhases(runId: string): Promise<Record<string, number>> {
    return fetchJson<Record<string, number>>(`/api/runs/${encodeURIComponent(runId)}/phases`);
  },

  getResources(runId: string, scope: "task" | "run" = "task", taskId?: string): Promise<ResourceSeriesResponse> {
    const query = new URLSearchParams({ scope });
    if (taskId && scope === "task") query.set("task_id", taskId);
    return fetchJson<ResourceSeriesResponse>(
      `/api/runs/${encodeURIComponent(runId)}/resources?${query.toString()}`
    );
  },

  getEvaluation(runId: string, taskId: string): Promise<EvaluationDetail> {
    return fetchJson<EvaluationDetail>(
      `/api/runs/${encodeURIComponent(runId)}/tasks/${encodeURIComponent(taskId)}/evaluation`
    );
  },

  getArtifact(runId: string, relativePath: string, confirmSensitive = false): Promise<ArtifactContentResponse> {
    const query = confirmSensitive ? "?confirm_sensitive=true" : "";
    const encodedPath = relativePath.split("/").map(encodeURIComponent).join("/");
    return fetchJson<ArtifactContentResponse>(
      `/api/runs/${encodeURIComponent(runId)}/artifacts/${encodedPath}${query}`
    );
  },

  compareRuns(runIds: string[]): Promise<RunComparisonResponse> {
    const query = new URLSearchParams();
    for (const id of runIds) query.append("run_ids", id);
    return fetchJson<RunComparisonResponse>(`/api/runs/compare?${query.toString()}`);
  },

  listProfiles(): Promise<ProfileDescriptor[]> {
    return fetchJson<ProfileDescriptor[]>("/api/profiles");
  },

  listJobs(): Promise<ActiveJobStatus[]> {
    return fetchJson<ActiveJobStatus[]>("/api/jobs");
  },

  launchRun(payload: LaunchRunRequest): Promise<LaunchRunResponse> {
    return fetchJson<LaunchRunResponse>("/api/jobs/launch", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  stopRun(jobOrRunId: string): Promise<ActiveJobStatus> {
    return fetchJson<ActiveJobStatus>(`/api/jobs/${encodeURIComponent(jobOrRunId)}/stop`, {
      method: "POST",
    });
  },

  archiveRun(runId: string): Promise<{ run_id: string; action: string; detail: string }> {
    return fetchJson(`/api/runs/${encodeURIComponent(runId)}/archive`, {
      method: "POST",
    });
  },

  deleteRun(runId: string): Promise<{ run_id: string; action: string; detail: string }> {
    return fetchJson(`/api/runs/${encodeURIComponent(runId)}`, {
      method: "DELETE",
    });
  },

  listLLMSettings(): Promise<LLMSetting[]> {
    return fetchJson<LLMSetting[]>("/api/settings/llm");
  },

  createLLMSetting(payload: LLMSettingUpsert): Promise<LLMSetting> {
    return fetchJson<LLMSetting>("/api/settings/llm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  updateLLMSetting(id: string, payload: LLMSettingUpsert): Promise<LLMSetting> {
    return fetchJson<LLMSetting>(`/api/settings/llm/${encodeURIComponent(id)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  setDefaultLLMSetting(id: string): Promise<LLMSetting> {
    return fetchJson<LLMSetting>(`/api/settings/llm/${encodeURIComponent(id)}/default`, {
      method: "POST",
    });
  },

  deleteLLMSetting(id: string): Promise<{ id: string; deleted: boolean }> {
    return fetchJson(`/api/settings/llm/${encodeURIComponent(id)}`, {
      method: "DELETE",
    });
  },

  testSavedLLMSetting(id: string): Promise<LLMTestResponse> {
    return fetchJson<LLMTestResponse>(`/api/settings/llm/${encodeURIComponent(id)}/test`, {
      method: "POST",
    });
  },

  testLLMPayload(payload: LLMTestRequest): Promise<LLMTestResponse> {
    return fetchJson<LLMTestResponse>("/api/settings/llm/test", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
  },

  subscribeRunStream(
    runId: string,
    handlers: {
      onTimeline: (event: TimelineEvent) => void;
      onResource: (payload: { scope: string; task_id: string | null; point: ResourcePoint }) => void;
      onComplete: () => void;
      onError?: () => void;
    }
  ): () => void {
    const source = new EventSource(`/api/runs/${encodeURIComponent(runId)}/stream`);
    source.addEventListener("timeline", (evt) => {
      try {
        handlers.onTimeline(JSON.parse((evt as MessageEvent).data) as TimelineEvent);
      } catch {
        // ignore malformed frame
      }
    });
    source.addEventListener("resource", (evt) => {
      try {
        handlers.onResource(
          JSON.parse((evt as MessageEvent).data) as {
            scope: string;
            task_id: string | null;
            point: ResourcePoint;
          }
        );
      } catch {
        // ignore malformed frame
      }
    });
    source.addEventListener("complete", () => {
      source.close();
      handlers.onComplete();
    });
    source.onerror = () => {
      handlers.onError?.();
    };
    return () => source.close();
  },
};

