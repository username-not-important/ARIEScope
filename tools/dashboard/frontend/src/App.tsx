import { useCallback, useEffect, useState } from "react";
import { FlaskConical, PlayCircle } from "lucide-react";
import { EmptyState } from "./components/common/EmptyState";
import { ErrorBanner } from "./components/common/ErrorBanner";
import { SkeletonRows } from "./components/common/SkeletonRows";
import { CompareView } from "./components/compare/CompareView";
import { RunDetailView } from "./components/detail/RunDetailView";
import { LaunchView } from "./components/launch/LaunchView";
import { SidebarNav, type NavSection } from "./components/layout/SidebarNav";
import { RunFilterBar } from "./components/runs/RunFilterBar";
import { RunsTable } from "./components/runs/RunsTable";
import { SettingsView } from "./components/settings/SettingsView";
import { useActiveJobs } from "./hooks/useActiveJobs";
import { useRuns } from "./hooks/useRuns";
import type { LaunchRunResponse } from "./types/api";
import { apiClient } from "./utils/apiClient";

function readInitialRoute(): {
  section: NavSection;
  runId: string | null;
  compareIds: string[];
} {
  const params = new URLSearchParams(window.location.search);
  const view = params.get("view");
  const runId = params.get("run");
  const ids = (params.get("ids") || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  if (view === "launch") return { section: "launch", runId: null, compareIds: ids };
  if (view === "compare") return { section: "compare", runId: null, compareIds: ids };
  if (view === "settings") return { section: "settings", runId: null, compareIds: ids };
  return { section: "runs", runId: runId || null, compareIds: ids };
}

export function App() {
  const initial = readInitialRoute();
  const [section, setSection] = useState<NavSection>(initial.section);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(initial.runId);
  const [compareIds, setCompareIds] = useState<string[]>(initial.compareIds);
  const [launchNotice, setLaunchNotice] = useState<LaunchRunResponse | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);
  const [pendingLaunchJobId, setPendingLaunchJobId] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams();
    if (section === "launch") {
      params.set("view", "launch");
    } else if (section === "compare") {
      params.set("view", "compare");
      if (compareIds.length > 0) params.set("ids", compareIds.join(","));
    } else if (section === "settings") {
      params.set("view", "settings");
    } else if (selectedRunId) {
      params.set("run", selectedRunId);
    }
    const qs = params.toString();
    const nextUrl = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    window.history.replaceState(null, "", nextUrl);
  }, [section, selectedRunId, compareIds]);

  const { runs, loading, reindexing, error, filters, setFilters, refresh, reindex } = useRuns();
  const { jobs, activeJobs, refresh: refreshJobs, stopJob } = useActiveJobs(refresh);

  const handleToggleCompare = useCallback((runId: string) => {
    setCompareIds((prev) =>
      prev.includes(runId) ? prev.filter((id) => id !== runId) : prev.length < 6 ? [...prev, runId] : prev
    );
  }, []);

  const handleSelectSection = (next: NavSection) => {
    setSection(next);
    setSelectedRunId(null);
  };

  const handleOpenRun = useCallback((runId: string) => {
    setSection("runs");
    setSelectedRunId(runId);
  }, []);

  // Automatically navigate to a newly launched run as soon as its run_id appears.
  useEffect(() => {
    if (!pendingLaunchJobId) return;
    const job = jobs.find((j) => j.job_id === pendingLaunchJobId);
    if (job?.run_id) {
      setPendingLaunchJobId(null);
      handleOpenRun(job.run_id);
    } else if (job && (job.status === "failed" || job.status === "stopped")) {
      setPendingLaunchJobId(null);
    }
  }, [pendingLaunchJobId, jobs, handleOpenRun]);

  const handleLaunched = (res: LaunchRunResponse) => {
    setLaunchNotice(res);
    void refreshJobs();
    void refresh();
    if (res.run_id) {
      setPendingLaunchJobId(null);
      handleOpenRun(res.run_id);
    } else {
      setPendingLaunchJobId(res.job_id);
      setSection("runs");
      setSelectedRunId(null);
    }
  };

  const handleArchiveRuns = async (runIds: string[]) => {
    for (const id of runIds) {
      await apiClient.archiveRun(id);
    }
    setCompareIds((prev) => prev.filter((id) => !runIds.includes(id)));
    if (selectedRunId && runIds.includes(selectedRunId)) setSelectedRunId(null);
    setActionNotice(`Archived ${runIds.length} run(s) to runs/.archived/.`);
    await refresh();
  };

  const handleDeleteRuns = async (runIds: string[]) => {
    const label = runIds.length === 1 ? runIds[0] : `${runIds.length} selected runs`;
    if (!window.confirm(`Permanently delete ${label} from runs/ and the Postgres index?`)) {
      return;
    }
    for (const id of runIds) {
      await apiClient.deleteRun(id);
    }
    setCompareIds((prev) => prev.filter((id) => !runIds.includes(id)));
    if (selectedRunId && runIds.includes(selectedRunId)) setSelectedRunId(null);
    setActionNotice(`Permanently deleted ${runIds.length} run(s).`);
    await refresh();
  };

  return (
    <div className="app-shell">
      <SidebarNav
        activeSection={section}
        onSelectSection={handleSelectSection}
        totalRuns={runs.length}
        selectedCompareCount={compareIds.length}
        activeJobs={activeJobs}
        onOpenRun={handleOpenRun}
        onStopJob={(id) => void stopJob(id)}
      />

      <main className="main-stage">
        {section === "launch" ? (
          <LaunchView onLaunched={handleLaunched} onOpenSettings={() => handleSelectSection("settings")} />
        ) : section === "settings" ? (
          <SettingsView />
        ) : section === "compare" ? (
          <CompareView
            allRuns={runs}
            selectedIds={compareIds}
            onToggleId={handleToggleCompare}
            onOpenRun={handleOpenRun}
          />
        ) : selectedRunId ? (
          <RunDetailView
            runId={selectedRunId}
            onBack={() => setSelectedRunId(null)}
            onStopRun={(id) => void stopJob(id)}
            onArchiveRun={(id) => void handleArchiveRuns([id])}
            onDeleteRun={(id) => void handleDeleteRuns([id])}
          />
        ) : (
          <div>
            <div className="page-header">
              <div>
                <h1 className="page-title">Experiments</h1>
                <p className="page-subtitle">
                  Browse Postgres-indexed ARIES runs from <code className="mono">runs/</code>, inspect correlated
                  trajectories and resource curves, or select runs to compare.
                </p>
              </div>
              <button type="button" className="btn btn-primary" onClick={() => setSection("launch")}>
                <PlayCircle size={15} strokeWidth={1.85} />
                New Experiment
              </button>
            </div>

            {launchNotice ? (
              <div className="banner banner-info" style={{ marginBottom: "16px" }}>
                <div style={{ flex: 1 }}>
                  <strong>Launched {launchNotice.profile_name}</strong> ({launchNotice.job_id}).{" "}
                  Watch progress in the Live Jobs panel on the left; once ARIES creates its run folder, click{" "}
                  <strong>Inspect</strong> to stream live telemetry.
                </div>
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => setLaunchNotice(null)}
                >
                  Dismiss
                </button>
              </div>
            ) : null}

            {actionNotice ? (
              <div className="banner banner-ok" style={{ marginBottom: "16px" }}>
                <div style={{ flex: 1 }}>{actionNotice}</div>
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => setActionNotice(null)}
                >
                  Dismiss
                </button>
              </div>
            ) : null}

            {error ? (
              <ErrorBanner
                message={error}
                recovery="Ensure the ARIES Dashboard FastAPI server (port 8450) and local Postgres (port 5433) are running."
                onRetry={() => void refresh()}
              />
            ) : null}

            <RunFilterBar
              filters={filters}
              onChangeFilters={setFilters}
              onReindex={() => void reindex()}
              reindexing={reindexing}
              selectedCompareIds={compareIds}
              onOpenCompare={() => setSection("compare")}
              onBulkArchive={() => void handleArchiveRuns(compareIds)}
              onBulkDelete={() => void handleDeleteRuns(compareIds)}
            />

            {loading ? (
              <SkeletonRows rows={5} />
            ) : runs.length === 0 ? (
              <EmptyState
                icon={<FlaskConical size={24} />}
                title="No indexed ARIES runs match this view"
                description="Run an experiment from the launcher or click Sync runs/ to index existing directories under runs/."
                action={
                  <button type="button" className="btn btn-primary" onClick={() => setSection("launch")}>
                    <PlayCircle size={15} />
                    Launch first experiment
                  </button>
                }
              />
            ) : (
              <RunsTable
                runs={runs}
                selectedCompareIds={compareIds}
                onToggleCompare={handleToggleCompare}
                onOpenRun={handleOpenRun}
                onArchiveRun={(id) => void handleArchiveRuns([id])}
                onDeleteRun={(id) => void handleDeleteRuns([id])}
              />
            )}
          </div>
        )}
      </main>
    </div>
  );
}
