import { useState } from "react";
import { Archive, ArrowLeft, ExternalLink, RefreshCw, Square, Trash2 } from "lucide-react";
import { useRunDetail } from "../../hooks/useRunDetail";
import type { TimelineEvent } from "../../types/api";
import { formatDuration, formatTimestamp } from "../../utils/format";
import { ErrorBanner } from "../common/ErrorBanner";
import { SkeletonRows } from "../common/SkeletonRows";
import { StatusBadge } from "../common/StatusBadge";
import { IntegrityStrip } from "../runs/IntegrityStrip";
import { CriticalPathSyncChart } from "../visualizations/CriticalPathSyncChart";
import { ArtifactsTab } from "./ArtifactsTab";
import { ResourcesTab } from "./ResourcesTab";
import { SummaryTab } from "./SummaryTab";
import { TrajectoryTab } from "./TrajectoryTab";

interface RunDetailViewProps {
  runId: string;
  onBack: () => void;
  onStopRun?: (runId: string) => void;
  onArchiveRun?: (runId: string) => void;
  onDeleteRun?: (runId: string) => void;
}

type DetailTab = "summary" | "trajectory" | "resources" | "artifacts";

export function RunDetailView({
  runId,
  onBack,
  onStopRun,
  onArchiveRun,
  onDeleteRun,
}: RunDetailViewProps) {
  const {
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
    reload,
  } = useRunDetail(runId);

  const initialTab = (() => {
    const raw = new URLSearchParams(window.location.search).get("tab");
    if (raw === "trajectory" || raw === "resources" || raw === "artifacts") return raw;
    return "summary";
  })();
  const [tab, setTab] = useState<DetailTab>(initialTab);
  const [focusedEventId, setFocusedEventId] = useState<string | null>(null);
  const [focusedArtifact, setFocusedArtifact] = useState<string | null>(null);

  if (loading && !detail) {
    return <SkeletonRows rows={6} />;
  }

  if (error && !detail) {
    return (
      <div>
        <button type="button" className="btn btn-ghost" onClick={onBack} style={{ marginBottom: "14px" }}>
          <ArrowLeft size={15} /> Back to experiments
        </button>
        <ErrorBanner message={error} recovery="Verify that the run directory still exists under runs/." onRetry={reload} />
      </div>
    );
  }

  if (!detail) return null;

  const { summary, tasks, infrastructure, artifacts, phoenix_url } = detail;
  const activeTask = tasks.find((t) => t.task_id === selectedTaskId) ?? tasks[0] ?? null;

  const handleSelectSwimlaneEvent = (ev: TimelineEvent) => {
    setFocusedEventId(ev.id);
    setTab("trajectory");
  };

  const handleJumpToArtifact = (relPath: string) => {
    setFocusedArtifact(relPath);
    setTab("artifacts");
  };

  return (
    <div>
      <div style={{ marginBottom: "12px" }}>
        <button type="button" className="btn btn-sm btn-ghost" onClick={onBack}>
          <ArrowLeft size={14} /> Experiments
        </button>
      </div>

      <div className="page-header">
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
            <h1 className="page-title">{summary.name}</h1>
            <StatusBadge status={summary.status} label={streaming ? "Streaming Live" : undefined} />
            {streaming ? <span className="live-dot" aria-label="Live stream connected" /> : null}
          </div>
          <div className="mono" style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)", marginTop: "4px" }}>
            {summary.run_id} · Started {formatTimestamp(summary.started_at)}
          </div>
        </div>

        <div className="filter-group">
          {phoenix_url ? (
            <a href={phoenix_url} target="_blank" rel="noreferrer" className="btn btn-sm">
              <ExternalLink size={13} /> Arize Phoenix
            </a>
          ) : null}
          {summary.is_active && onStopRun ? (
            <button type="button" className="btn btn-sm btn-danger" onClick={() => onStopRun(summary.run_id)}>
              <Square size={12} /> Stop Run
            </button>
          ) : null}
          {!summary.is_active && onArchiveRun ? (
            <button type="button" className="btn btn-sm" onClick={() => onArchiveRun(summary.run_id)}>
              <Archive size={13} /> Archive
            </button>
          ) : null}
          {!summary.is_active && onDeleteRun ? (
            <button type="button" className="btn btn-sm btn-danger" onClick={() => onDeleteRun(summary.run_id)}>
              <Trash2 size={13} /> Delete
            </button>
          ) : null}
          <button type="button" className="btn btn-sm" onClick={() => void reload()}>
            <RefreshCw size={13} /> Refresh
          </button>
        </div>
      </div>

      {error ? <ErrorBanner message={error} onRetry={reload} /> : null}

      {/* Compact Telemetry Ribbon */}
      <div className="telemetry-ribbon">
        <div className="ribbon-cell">
          <div className="ribbon-label">Harness</div>
          <div className="ribbon-value">{summary.harness_type || "—"}</div>
        </div>
        <div className="ribbon-cell">
          <div className="ribbon-label">Benchmark</div>
          <div className="ribbon-value">{summary.benchmark_type || "—"}</div>
        </div>
        <div className="ribbon-cell">
          <div className="ribbon-label">Model</div>
          <div className="ribbon-value mono" title={summary.model_id || undefined}>
            {summary.model_id || summary.model_provider || "—"}
          </div>
        </div>
        <div className="ribbon-cell">
          <div className="ribbon-label">Duration</div>
          <div className="ribbon-value mono">{formatDuration(summary.duration_ms)}</div>
        </div>
        <div className="ribbon-cell">
          <div className="ribbon-label">Bridge Calls</div>
          <div className="ribbon-value mono">{summary.tool_call_count}</div>
        </div>
        <div className="ribbon-cell">
          <div className="ribbon-label">Substrate</div>
          <div className="ribbon-value mono" style={{ fontSize: "var(--text-xs)" }}>
            {summary.substrates.length > 0 ? summary.substrates.join(", ") : summary.deployment_backend || "—"}
          </div>
        </div>
      </div>

      {/* Task switcher for multi-task runs */}
      {tasks.length > 1 ? (
        <div className="filter-bar">
          <div className="filter-group">
            <span style={{ fontSize: "var(--text-xs)", fontWeight: 600, color: "var(--ink-secondary)" }}>Task:</span>
            {tasks.map((t) => (
              <button
                key={t.task_id}
                type="button"
                className={`chip ${t.task_id === activeTask?.task_id ? "active" : ""}`}
                onClick={() => void selectTask(t.task_id)}
              >
                {t.task_id}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      {/* Four-gate lifecycle separation */}
      {activeTask ? <IntegrityStrip task={activeTask} infrastructure={infrastructure} /> : null}

      {/* Signature Move: Synchronized Trajectory + Resource Profile */}
      {timeline.length > 0 || (taskResources && taskResources.points.length > 0) ? (
        <CriticalPathSyncChart
          timeline={timeline}
          resources={taskResources}
          onSelectEvent={handleSelectSwimlaneEvent}
        />
      ) : null}

      {/* Progressive Disclosure Tabs */}
      <div className="tab-bar" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "summary"}
          className={`tab-btn ${tab === "summary" ? "active" : ""}`}
          onClick={() => setTab("summary")}
        >
          Summary &amp; Verdict
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "trajectory"}
          className={`tab-btn ${tab === "trajectory" ? "active" : ""}`}
          onClick={() => setTab("trajectory")}
        >
          Trajectory &amp; Tools
          <span className="tab-count">{timeline.length}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "resources"}
          className={`tab-btn ${tab === "resources" ? "active" : ""}`}
          onClick={() => setTab("resources")}
        >
          Resources &amp; Substrates
          <span className="tab-count">{taskResources?.points.length ?? 0}</span>
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "artifacts"}
          className={`tab-btn ${tab === "artifacts" ? "active" : ""}`}
          onClick={() => setTab("artifacts")}
        >
          Evidence Files
          <span className="tab-count">{artifacts.length}</span>
        </button>
      </div>

      {tab === "summary" ? (
        <SummaryTab
          detail={detail}
          task={activeTask}
          evaluation={evaluation}
          phases={phases}
          onJumpToArtifact={handleJumpToArtifact}
        />
      ) : null}
      {tab === "trajectory" ? <TrajectoryTab events={timeline} focusedEventId={focusedEventId} /> : null}
      {tab === "resources" ? (
        <ResourcesTab taskResources={taskResources} infraResources={infraResources} />
      ) : null}
      {tab === "artifacts" ? (
        <ArtifactsTab runId={runId} artifacts={artifacts} initialPath={focusedArtifact} />
      ) : null}
    </div>
  );
}
