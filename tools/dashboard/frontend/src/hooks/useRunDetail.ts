import { useCallback, useEffect, useState } from "react";
import type {
  EvaluationDetail,
  ResourcePoint,
  ResourceSeriesResponse,
  RunDetail,
  TimelineEvent,
} from "../types/api";
import { apiClient } from "../utils/apiClient";

export function useRunDetail(runId: string | null) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [selectedTaskId, setSelectedTaskId] = useState<string | null>(null);
  const [timeline, setTimeline] = useState<TimelineEvent[]>([]);
  const [phases, setPhases] = useState<Record<string, number>>({});
  const [taskResources, setTaskResources] = useState<ResourceSeriesResponse | null>(null);
  const [infraResources, setInfraResources] = useState<ResourceSeriesResponse | null>(null);
  const [evaluation, setEvaluation] = useState<EvaluationDetail | null>(null);
  const [streaming, setStreaming] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadFull = useCallback(async (id: string, taskOverride?: string | null) => {
    setLoading(true);
    setError(null);
    try {
      const [runDetail, phaseMap, infraRes] = await Promise.all([
        apiClient.getRun(id),
        apiClient.getPhases(id),
        apiClient.getResources(id, "run"),
      ]);
      setDetail(runDetail);
      setPhases(phaseMap);
      setInfraResources(infraRes);

      const tid = taskOverride ?? runDetail.tasks[0]?.task_id ?? null;
      setSelectedTaskId(tid);

      const [tl, taskRes, evalDetail] = await Promise.all([
        apiClient.getTimeline(id, tid ?? undefined),
        tid ? apiClient.getResources(id, "task", tid) : Promise.resolve(null),
        tid ? apiClient.getEvaluation(id, tid) : Promise.resolve(null),
      ]);
      setTimeline(tl);
      setTaskResources(taskRes);
      setEvaluation(evalDetail);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load run details");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!runId) {
      setDetail(null);
      return;
    }
    void loadFull(runId, null);
  }, [runId, loadFull]);

  const selectTask = useCallback(
    async (taskId: string) => {
      if (!runId) return;
      setSelectedTaskId(taskId);
      try {
        const [tl, taskRes, evalDetail] = await Promise.all([
          apiClient.getTimeline(runId, taskId),
          apiClient.getResources(runId, "task", taskId),
          apiClient.getEvaluation(runId, taskId),
        ]);
        setTimeline(tl);
        setTaskResources(taskRes);
        setEvaluation(evalDetail);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to switch task");
      }
    },
    [runId]
  );

  // Live SSE streaming when the run is active
  useEffect(() => {
    if (!runId || !detail?.summary.is_active) {
      setStreaming(false);
      return;
    }
    setStreaming(true);
    const unsubscribe = apiClient.subscribeRunStream(runId, {
      onTimeline: (ev) => {
        setTimeline((prev) => {
          if (prev.some((existing) => existing.id === ev.id)) return prev;
          return [...prev, ev];
        });
      },
      onResource: ({ scope, task_id, point }: { scope: string; task_id: string | null; point: ResourcePoint }) => {
        if (scope === "run") {
          setInfraResources((prev) => {
            const base: ResourceSeriesResponse = prev ?? {
              scope: "run",
              status: "running",
              reason: null,
              error: null,
              schema_version: 6,
              interval_ms: 1000,
              substrates: [],
              components: [],
              points: [],
            };
            if (base.points.some((p) => p.sequence === point.sequence && p.runtime_id === point.runtime_id)) {
              return base;
            }
            return { ...base, status: "running", points: [...base.points, point] };
          });
        } else if (!selectedTaskId || task_id === selectedTaskId) {
          setTaskResources((prev) => {
            const base: ResourceSeriesResponse = prev ?? {
              scope: "task",
              status: "running",
              reason: null,
              error: null,
              schema_version: 6,
              interval_ms: 1000,
              substrates: [],
              components: [],
              points: [],
            };
            if (base.points.some((p) => p.sequence === point.sequence && p.runtime_id === point.runtime_id)) {
              return base;
            }
            return { ...base, status: "running", points: [...base.points, point] };
          });
        }
      },
      onComplete: () => {
        setStreaming(false);
        void loadFull(runId, selectedTaskId);
      },
      onError: () => {
        setStreaming(false);
      },
    });
    return () => {
      unsubscribe();
      setStreaming(false);
    };
  }, [runId, detail?.summary.is_active, selectedTaskId, loadFull]);

  return {
    detail,
    selectedTaskId,
    selectTask,
    timeline,
    phases,
    taskResources,
    infraResources,
    evaluation,
    streaming,
    loading,
    error,
    reload: () => (runId ? loadFull(runId, selectedTaskId) : Promise.resolve()),
  };
}

