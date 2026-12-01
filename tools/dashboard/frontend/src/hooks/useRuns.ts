import { useCallback, useEffect, useState } from "react";
import type { RunSummary } from "../types/api";
import { apiClient } from "../utils/apiClient";

export interface RunFilters {
  search: string;
  status: string;
  harness: string;
}

export function useRuns() {
  const [runs, setRuns] = useState<RunSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [reindexing, setReindexing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [filters, setFilters] = useState<RunFilters>({ search: "", status: "", harness: "" });

  const refresh = useCallback(async () => {
    try {
      setError(null);
      const data = await apiClient.listRuns({
        search: filters.search || undefined,
        status: filters.status || undefined,
        harness: filters.harness || undefined,
      });
      setRuns(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load runs");
    } finally {
      setLoading(false);
    }
  }, [filters]);

  useEffect(() => {
    setLoading(true);
    void refresh();
  }, [refresh]);

  const reindex = useCallback(async () => {
    setReindexing(true);
    try {
      await apiClient.reindexRuns();
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reindex runs/");
    } finally {
      setReindexing(false);
    }
  }, [refresh]);

  return { runs, loading, reindexing, error, filters, setFilters, refresh, reindex };
}

