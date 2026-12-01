import { useCallback, useEffect, useState } from "react";
import type { ActiveJobStatus } from "../types/api";
import { apiClient } from "../utils/apiClient";

export function useActiveJobs(onJobStatusChange?: () => void) {
  const [jobs, setJobs] = useState<ActiveJobStatus[]>([]);

  const refresh = useCallback(async () => {
    try {
      const next = await apiClient.listJobs();
      setJobs((prev) => {
        const prevActive = prev.filter((j) => j.status === "running" || j.status === "starting").length;
        const nextActive = next.filter((j) => j.status === "running" || j.status === "starting").length;
        if (prevActive !== nextActive && onJobStatusChange) {
          onJobStatusChange();
        }
        return next;
      });
    } catch {
      // background poll; avoid noisy errors
    }
  }, [onJobStatusChange]);

  useEffect(() => {
    void refresh();
    const hasActive = jobs.some((j) => j.status === "running" || j.status === "starting");
    const timer = window.setInterval(() => void refresh(), hasActive ? 1500 : 6000);
    return () => window.clearInterval(timer);
  }, [refresh, jobs]);

  const stopJob = useCallback(
    async (jobOrRunId: string) => {
      await apiClient.stopRun(jobOrRunId);
      await refresh();
    },
    [refresh]
  );

  const activeJobs = jobs.filter((j) => j.status === "running" || j.status === "starting");
  return { jobs, activeJobs, refresh, stopJob };
}

