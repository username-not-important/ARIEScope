import { useEffect, useState } from "react";
import { Columns2 } from "lucide-react";
import type { RunComparisonEntry, RunSummary } from "../../types/api";
import { apiClient } from "../../utils/apiClient";
import { formatBytes, formatDuration, formatNumber, formatPercent } from "../../utils/format";
import { EmptyState } from "../common/EmptyState";
import { ErrorBanner } from "../common/ErrorBanner";
import { SkeletonRows } from "../common/SkeletonRows";
import { StatusBadge } from "../common/StatusBadge";
import { PhaseBreakdownBar } from "../visualizations/PhaseBreakdownBar";

interface CompareViewProps {
  allRuns: RunSummary[];
  selectedIds: string[];
  onToggleId: (runId: string) => void;
  onOpenRun: (runId: string) => void;
}

export function CompareView({ allRuns, selectedIds, onToggleId, onOpenRun }: CompareViewProps) {
  const [entries, setEntries] = useState<RunComparisonEntry[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (selectedIds.length < 2) {
      setEntries([]);
      return;
    }
    let mounted = true;
    setLoading(true);
    setError(null);
    apiClient
      .compareRuns(selectedIds)
      .then((resp) => {
        if (mounted) setEntries(resp.runs);
      })
      .catch((err) => {
        if (mounted) setError(err instanceof Error ? err.message : "Failed to compare runs");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, [selectedIds]);

  const peakMetric = (entry: RunComparisonEntry, component: string, field: "cpu" | "mem") => {
    const match = entry.component_resources.find((c) => c.component === component);
    if (!match) return "Unavailable";
    if (field === "cpu") return formatPercent(match.peak_cpu_percent);
    return formatBytes(match.peak_memory_bytes);
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Compare Runs</h1>
          <p className="page-subtitle">
            Compare outcomes, critical-path timings, tokens, and resource peaks side by side. Missing or unsupported
            measurements are shown as unavailable, never zero.
          </p>
        </div>
      </div>

      {/* Quick run picker chips */}
      <div className="panel panel-padded" style={{ marginBottom: "18px" }}>
        <div style={{ fontSize: "var(--text-xs)", fontWeight: 600, color: "var(--ink-secondary)", marginBottom: "8px" }}>
          Select 2 to 6 runs to compare ({selectedIds.length} selected)
        </div>
        <div className="filter-group">
          {allRuns.slice(0, 14).map((r) => {
            const active = selectedIds.includes(r.run_id);
            return (
              <button
                key={r.run_id}
                type="button"
                className={`chip ${active ? "active" : ""}`}
                onClick={() => onToggleId(r.run_id)}
              >
                <span>{r.name}</span>
                <span className="mono" style={{ opacity: 0.72 }}>
                  {r.run_id.slice(0, 15)}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      {error ? <ErrorBanner message={error} /> : null}

      {selectedIds.length < 2 ? (
        <EmptyState
          icon={<Columns2 size={22} />}
          title="Select at least two runs to compare"
          description="Pick runs using the chips above or checkboxes in the Experiments table to inspect outcome differences, phase timings, and substrate resource peaks side by side."
        />
      ) : loading ? (
        <SkeletonRows rows={6} />
      ) : (
        <div className="panel">
          <div className="data-table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ width: "180px" }}>Metric</th>
                  {entries.map((entry) => (
                    <th key={entry.summary.run_id}>
                      <button
                        type="button"
                        className="btn btn-sm btn-ghost"
                        style={{ padding: 0, fontWeight: 600, color: "var(--accent)" }}
                        onClick={() => onOpenRun(entry.summary.run_id)}
                      >
                        {entry.summary.name}
                      </button>
                      <div className="mono" style={{ fontSize: "0.7rem", color: "var(--ink-muted)", fontWeight: 400 }}>
                        {entry.summary.run_id}
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td style={{ fontWeight: 600 }}>Run Status</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id}>
                      <StatusBadge status={e.summary.status} />
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Harness / Benchmark</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id}>
                      {e.summary.harness_type || "—"} · {e.summary.benchmark_type || "—"}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Model</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} className="mono">
                      {e.summary.model_id || e.summary.model_provider || "Unavailable"}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Harness vs. Eval Pass</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} className="mono tabular">
                      Harness {e.summary.harness_succeeded_count}/{e.summary.task_count} · Eval{" "}
                      {e.summary.evaluation_passed_count}/{e.summary.task_count}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Wall-Clock Duration</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} className="mono tabular">
                      {formatDuration(e.summary.duration_ms)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Bridge Tool Calls</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} className="mono tabular">
                      {e.summary.tool_call_count}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Total / Cached Tokens</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} className="mono tabular">
                      {e.total_tokens !== null
                        ? `${formatNumber(e.total_tokens)} (${formatNumber(e.cached_tokens)} cached)`
                        : "Unavailable"}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Observer &amp; Substrates</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id}>
                      <StatusBadge status={e.summary.observer_status} />
                      <div className="mono" style={{ fontSize: "0.72rem", color: "var(--ink-muted)", marginTop: "4px" }}>
                        {e.summary.substrates.length > 0 ? e.summary.substrates.join(", ") : "Unavailable"}
                      </div>
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Peak Harness CPU / Mem</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} className="mono tabular">
                      {peakMetric(e, "harness", "cpu")} · {peakMetric(e, "harness", "mem")}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Peak Sandbox CPU / Mem</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} className="mono tabular">
                      {peakMetric(e, "sandbox", "cpu")} · {peakMetric(e, "sandbox", "mem")}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td style={{ fontWeight: 600 }}>Phase Breakdown</td>
                  {entries.map((e) => (
                    <td key={e.summary.run_id} style={{ minWidth: "240px" }}>
                      <PhaseBreakdownBar phases={e.phase_durations_ms} />
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

