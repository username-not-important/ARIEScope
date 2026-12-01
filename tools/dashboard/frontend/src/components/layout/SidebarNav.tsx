import {
  Activity,
  Columns2,
  FlaskConical,
  ListChecks,
  PlayCircle,
  Settings,
  Square,
} from "lucide-react";
import type { ActiveJobStatus } from "../../types/api";

export type NavSection = "runs" | "launch" | "compare" | "settings";

interface SidebarNavProps {
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
  totalRuns: number;
  selectedCompareCount: number;
  activeJobs: ActiveJobStatus[];
  onOpenRun: (runId: string) => void;
  onStopJob: (jobId: string) => void;
}

export function SidebarNav({
  activeSection,
  onSelectSection,
  totalRuns,
  selectedCompareCount,
  activeJobs,
  onOpenRun,
  onStopJob,
}: SidebarNavProps) {
  return (
    <aside className="sidebar-rail" aria-label="Primary navigation">
      <div className="sidebar-brand">
        <span className="brand-mark" aria-hidden="true">
          <FlaskConical size={16} strokeWidth={2} />
        </span>
        <div>
          <div className="brand-title">ARIES</div>
          <div className="brand-sub">Research Workbench</div>
        </div>
      </div>

      <nav className="rail-nav">
        <button
          type="button"
          className={`rail-btn ${activeSection === "runs" ? "active" : ""}`}
          onClick={() => onSelectSection("runs")}
        >
          <span className="rail-btn-left">
            <ListChecks size={16} strokeWidth={1.75} />
            <span>Experiments</span>
          </span>
          <span className="rail-count">{totalRuns}</span>
        </button>

        <button
          type="button"
          className={`rail-btn ${activeSection === "launch" ? "active" : ""}`}
          onClick={() => onSelectSection("launch")}
        >
          <span className="rail-btn-left">
            <PlayCircle size={16} strokeWidth={1.75} />
            <span>Run Experiment</span>
          </span>
        </button>

        <button
          type="button"
          className={`rail-btn ${activeSection === "compare" ? "active" : ""}`}
          onClick={() => onSelectSection("compare")}
        >
          <span className="rail-btn-left">
            <Columns2 size={16} strokeWidth={1.75} />
            <span>Compare Runs</span>
          </span>
          {selectedCompareCount > 0 ? (
            <span className="rail-count">{selectedCompareCount}</span>
          ) : null}
        </button>

        <button
          type="button"
          className={`rail-btn ${activeSection === "settings" ? "active" : ""}`}
          onClick={() => onSelectSection("settings")}
        >
          <span className="rail-btn-left">
            <Settings size={16} strokeWidth={1.75} />
            <span>Settings</span>
          </span>
        </button>
      </nav>

      <div className="rail-section">
        <div className="rail-section-title">Live Jobs</div>
        {activeJobs.length === 0 ? (
          <div style={{ padding: "4px 10px", fontSize: "var(--text-xs)", color: "var(--rail-muted)" }}>
            No active runs. Launch a profile to stream live telemetry.
          </div>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            {activeJobs.map((job) => (
              <div
                key={job.job_id}
                style={{
                  background: "var(--rail-surface)",
                  border: "1px solid var(--rail-border)",
                  borderRadius: "var(--radius-sm)",
                  padding: "9px 10px",
                  display: "flex",
                  flexDirection: "column",
                  gap: "6px",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "var(--text-xs)" }}>
                  <span className="live-dot" />
                  <span
                    style={{
                      fontWeight: 600,
                      color: "var(--rail-text)",
                      overflow: "hidden",
                      textOverflow: "ellipsis",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {job.profile_name}
                  </span>
                </div>
                <div style={{ display: "flex", gap: "6px" }}>
                  {job.run_id ? (
                    <button
                      type="button"
                      className="btn btn-sm btn-primary"
                      style={{ flex: 1 }}
                      onClick={() => onOpenRun(job.run_id!)}
                    >
                      <Activity size={12} />
                      Inspect
                    </button>
                  ) : (
                    <span style={{ fontSize: "var(--text-xs)", color: "var(--rail-muted)" }}>
                      Starting...
                    </span>
                  )}
                  <button
                    type="button"
                    className="btn btn-sm btn-danger"
                    title="Stop experiment"
                    onClick={() => onStopJob(job.job_id)}
                  >
                    <Square size={11} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rail-footer">
        <div>Canonical source: <code className="mono">runs/</code></div>
        <div style={{ marginTop: "3px" }}>Index: local Postgres</div>
      </div>
    </aside>
  );
}

