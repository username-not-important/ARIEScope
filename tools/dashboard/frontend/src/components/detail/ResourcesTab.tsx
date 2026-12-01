import { useState } from "react";
import { Cpu } from "lucide-react";
import type { ResourceSeriesResponse } from "../../types/api";
import { formatBytes, formatPercent } from "../../utils/format";
import { EmptyState } from "../common/EmptyState";
import { StatusBadge } from "../common/StatusBadge";
import { ResourceSeriesChart } from "../visualizations/ResourceSeriesChart";

interface ResourcesTabProps {
  taskResources: ResourceSeriesResponse | null;
  infraResources: ResourceSeriesResponse | null;
}

export function ResourcesTab({ taskResources, infraResources }: ResourcesTabProps) {
  const [scope, setScope] = useState<"task" | "run">("task");
  const active = scope === "task" ? taskResources : infraResources;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
      <div className="filter-bar" style={{ marginBottom: 0 }}>
        <div className="filter-group">
          <button
            type="button"
            className={`chip ${scope === "task" ? "active" : ""}`}
            onClick={() => setScope("task")}
          >
            Task Runtimes (Harness, Sandbox, Eval, GPU)
          </button>
          <button
            type="button"
            className={`chip ${scope === "run" ? "active" : ""}`}
            onClick={() => setScope("run")}
          >
            Shared Bridge Service (Run Scope)
          </button>
        </div>

        {active ? (
          <div className="filter-group" style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
            <StatusBadge status={active.status} />
            {active.schema_version ? <span className="mono">schema v{active.schema_version}</span> : null}
            {active.interval_ms ? <span className="mono">{active.interval_ms}ms interval</span> : null}
            {active.substrates.map((s) => (
              <span key={s} className="status-badge status-neutral mono">
                {s}
              </span>
            ))}
          </div>
        ) : null}
      </div>

      {!active || active.status === "not_enabled" ? (
        <EmptyState
          icon={<Cpu size={22} />}
          title="Resource telemetry not recorded"
          description="This scope has no monitor/index.json or resources.jsonl files. Enable monitoring in the profile to capture CPU, memory, and GPU observations."
        />
      ) : active.status === "unsupported" ? (
        <div className="banner banner-warn">
          <div>
            <strong>Measurement capability unsupported on this substrate</strong>
            <div style={{ marginTop: "4px", fontSize: "var(--text-xs)" }}>
              Reason: {active.reason || "No details recorded"}. ARIES preserves zero samples rather than fabricating idle readings.
            </div>
          </div>
        </div>
      ) : (
        <>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(420px, 1fr))", gap: "16px" }}>
            <ResourceSeriesChart series={active} metric="cpu" title="CPU Utilization (%)" />
            <ResourceSeriesChart series={active} metric="memory" title="Memory Usage" />
            {active.points.some((p) => p.gpu !== null) ? (
              <ResourceSeriesChart series={active} metric="gpu" title="GPU Utilization (%)" />
            ) : null}
          </div>

          <div className="panel">
            <div className="panel-header">
              <h3 className="panel-title">Component Coverage &amp; Peak Observations</h3>
              <span style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
                Initial CPU baselines are excluded from averages and never counted as 0%.
              </span>
            </div>
            <div className="data-table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Component</th>
                    <th>Substrate</th>
                    <th>Runtime</th>
                    <th className="tabular">Samples</th>
                    <th className="tabular">Peak CPU</th>
                    <th className="tabular">Avg CPU</th>
                    <th className="tabular">Peak Memory</th>
                    <th className="tabular">Memory Limit</th>
                  </tr>
                </thead>
                <tbody>
                  {active.components.map((c) => (
                    <tr key={`${c.component}-${c.runtime_id}`}>
                      <td style={{ fontWeight: 600 }}>{c.component}</td>
                      <td className="mono" style={{ fontSize: "var(--text-xs)" }}>
                        {c.substrate || "unspecified (v5)"}
                      </td>
                      <td className="mono" style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                        {c.runtime_name}
                      </td>
                      <td className="mono tabular">{c.sample_count}</td>
                      <td className="mono tabular">{formatPercent(c.peak_cpu_percent)}</td>
                      <td className="mono tabular">{formatPercent(c.avg_cpu_percent)}</td>
                      <td className="mono tabular">
                        {c.component === "gpu"
                          ? formatBytes(c.peak_gpu_memory_bytes)
                          : formatBytes(c.peak_memory_bytes)}
                      </td>
                      <td className="mono tabular">{formatBytes(c.memory_limit_bytes)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

