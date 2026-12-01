import { useEffect, useMemo, useState } from "react";
import { Lock, Play } from "lucide-react";
import type { LaunchRunResponse, LLMSetting, ProfileDescriptor } from "../../types/api";
import { apiClient } from "../../utils/apiClient";
import { Disclosure } from "../common/Disclosure";
import { ErrorBanner } from "../common/ErrorBanner";
import { SkeletonRows } from "../common/SkeletonRows";
import { ChargeNotice } from "./ChargeNotice";

interface LaunchViewProps {
  onLaunched: (result: LaunchRunResponse) => void;
  onOpenSettings: () => void;
}

export function LaunchView({ onLaunched, onOpenSettings }: LaunchViewProps) {
  const [profiles, setProfiles] = useState<ProfileDescriptor[]>([]);
  const [savedSettings, setSavedSettings] = useState<LLMSetting[]>([]);
  const [selectedSettingId, setSelectedSettingId] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const [selectedId, setSelectedId] = useState("");
  const [runName, setRunName] = useState("");
  const [harnessType, setHarnessType] = useState("");
  const [benchmarkType, setBenchmarkType] = useState("");
  const [tasksText, setTasksText] = useState("");
  const [modelId, setModelId] = useState("");
  const [modelBaseUrl, setModelBaseUrl] = useState("");
  const [apiKeyEnv, setApiKeyEnv] = useState("");
  const [apiKeyValue, setApiKeyValue] = useState("");

  useEffect(() => {
    let mounted = true;
    Promise.all([apiClient.listProfiles(), apiClient.listLLMSettings()])
      .then(([list, llmList]) => {
        if (!mounted) return;
        setProfiles(list);
        setSavedSettings(llmList);
        if (list.length > 0) {
          applyProfileDefaults(list[0]);
        }
      })
      .catch((err) => {
        if (mounted) setError(err instanceof Error ? err.message : "Failed to load profiles");
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });
    return () => {
      mounted = false;
    };
  }, []);

  const applyProfileDefaults = (p: ProfileDescriptor) => {
    setSelectedId(p.id);
    setSelectedSettingId("");
    setRunName(p.name);
    setHarnessType(p.harness_type || "");
    setBenchmarkType(p.benchmark_type || "");
    setTasksText(p.tasks.join(", "));
    setModelId(p.model_id || "");
    setModelBaseUrl(p.model_base_url || "");
    setApiKeyEnv(p.api_key_env || "");
    setApiKeyValue("");
  };

  const applySavedSetting = (settingId: string) => {
    setSelectedSettingId(settingId);
    const chosen = savedSettings.find((s) => s.id === settingId);
    if (!chosen) return;
    setModelBaseUrl(chosen.base_url);
    setApiKeyEnv(chosen.api_key_env);
    if (chosen.default_model) setModelId(chosen.default_model);
  };

  const selectedProfile = useMemo(
    () => profiles.find((p) => p.id === selectedId) ?? null,
    [profiles, selectedId]
  );

  const parsedTasks = useMemo(
    () =>
      tasksText
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean),
    [tasksText]
  );

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedProfile) return;
    setSubmitting(true);
    setError(null);
    try {
      const result = await apiClient.launchRun({
        profile_id: selectedProfile.id,
        llm_setting_id: selectedSettingId || undefined,
        run_name: runName !== selectedProfile.name ? runName : undefined,
        harness_type: harnessType !== (selectedProfile.harness_type || "") ? harnessType : undefined,
        benchmark_type: benchmarkType !== (selectedProfile.benchmark_type || "") ? benchmarkType : undefined,
        tasks:
          tasksText !== selectedProfile.tasks.join(", ") && parsedTasks.length > 0
            ? parsedTasks
            : undefined,
        model_id: modelId !== (selectedProfile.model_id || "") ? modelId : undefined,
        model_base_url: modelBaseUrl !== (selectedProfile.model_base_url || "") ? modelBaseUrl : undefined,
        api_key_env: apiKeyEnv !== (selectedProfile.api_key_env || "") ? apiKeyEnv : undefined,
        api_key_value: apiKeyValue.trim() ? apiKeyValue.trim() : undefined,
      });
      setApiKeyValue("");
      onLaunched(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to launch ARIES run");
    } finally {
      setSubmitting(false);
    }
  };

  if (loading) return <SkeletonRows rows={5} />;

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Run Experiment</h1>
          <p className="page-subtitle">
            Choose a base ARIES profile, inspect what will execute, optionally customize model or task parameters, and
            stream the run live.
          </p>
        </div>
      </div>

      {error ? (
        <ErrorBanner
          message={error}
          recovery="Confirm that bin/aries is built (`make build`) and the selected profile is valid."
        />
      ) : null}

      <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: "18px", maxWidth: "920px" }}>
        <div className="panel panel-padded" style={{ display: "flex", flexDirection: "column", gap: "16px" }}>
          <div className="field">
            <label htmlFor="profile-select" className="field-label">
              Base Profile
            </label>
            <select
              id="profile-select"
              className="select"
              value={selectedId}
              onChange={(e) => {
                const found = profiles.find((p) => p.id === e.target.value);
                if (found) applyProfileDefaults(found);
              }}
            >
              {profiles.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name} ({p.relative_path})
                </option>
              ))}
            </select>
            {selectedProfile ? (
              <div className="field-hint">{selectedProfile.description}</div>
            ) : null}
          </div>

          {selectedProfile ? (
            <ChargeNotice
              mayIncurCharges={selectedProfile.may_incur_charges}
              chargeNote={selectedProfile.charge_note}
            />
          ) : null}

          <div className="form-grid">
            <div className="field">
              <label htmlFor="harness-select" className="field-label">
                Agent Harness
              </label>
              <select
                id="harness-select"
                className="select"
                value={harnessType}
                onChange={(e) => setHarnessType(e.target.value)}
              >
                <option value="openclaw">OpenClaw</option>
                <option value="hermes">Hermes</option>
                <option value="codex">Codex</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="benchmark-select" className="field-label">
                Benchmark
              </label>
              <select
                id="benchmark-select"
                className="select"
                value={benchmarkType}
                onChange={(e) => setBenchmarkType(e.target.value)}
              >
                <option value="terminalbench2">Terminal-Bench 2</option>
                <option value="swebenchpro">SWE-bench Pro</option>
                <option value="deepresearchbench">Deep Research Bench</option>
                <option value="sweatlasqa">SWE-Atlas QA</option>
                <option value="toolathlon">Toolathlon</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="model-id-input" className="field-label">
                Model ID
              </label>
              <input
                id="model-id-input"
                type="text"
                className="input mono"
                value={modelId}
                onChange={(e) => setModelId(e.target.value)}
                placeholder="e.g. gpt-4o-mini or deepseek-chat"
              />
            </div>

            <div className="field">
              <label htmlFor="tasks-input" className="field-label">
                Task(s)
              </label>
              <input
                id="tasks-input"
                type="text"
                className="input mono"
                value={tasksText}
                onChange={(e) => setTasksText(e.target.value)}
                placeholder="fix-git"
              />
              <span className="field-hint">Comma-separated task IDs from the benchmark checkout.</span>
            </div>
          </div>

          <div className="field">
            <label htmlFor="saved-llm-select" className="field-label" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px" }}>
              <span>Saved LLM Endpoint (Postgres Settings)</span>
              <button type="button" className="btn btn-sm btn-ghost" style={{ padding: "2px 6px" }} onClick={onOpenSettings}>
                Manage in Settings
              </button>
            </label>
            <select
              id="saved-llm-select"
              className="select"
              value={selectedSettingId}
              onChange={(e) => applySavedSetting(e.target.value)}
            >
              <option value="">
                Use profile defaults ({selectedProfile?.model_base_url || "profile URL"})
              </option>
              {savedSettings.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} — {s.base_url} ({s.has_api_key ? `key ${s.api_key_masked}` : "no key"})
                </option>
              ))}
            </select>
          </div>

          <div className="field">
            <label htmlFor="api-key-input" className="field-label" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", flexWrap: "wrap" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
                <Lock size={12} />
                API Key Override (env: <code className="mono">{apiKeyEnv || "configured in profile"}</code>)
              </span>
              {(() => {
                const chosenSetting = savedSettings.find((s) => s.id === selectedSettingId);
                const dbMatch = chosenSetting?.has_api_key || savedSettings.some((s) => s.api_key_env === apiKeyEnv && s.has_api_key);
                const envMatch = selectedProfile?.api_key_configured && apiKeyEnv === (selectedProfile.api_key_env || "");
                const configured = dbMatch || envMatch;
                return apiKeyEnv ? (
                  <span className={`status-badge ${configured ? "status-ok" : "status-warn"}`}>
                    {dbMatch
                      ? "Stored in Settings DB"
                      : envMatch
                        ? "Detected in backend env"
                        : "Not configured — add in Settings or paste below"}
                  </span>
                ) : null;
              })()}
            </label>
            <input
              id="api-key-input"
              type="password"
              autoComplete="off"
              className="input mono"
              value={apiKeyValue}
              onChange={(e) => setApiKeyValue(e.target.value)}
              placeholder="Injected into child process env only — never written to profiles, Postgres, or logs"
            />
          </div>

          {/* Progressive disclosure for advanced overrides */}
          <div style={{ border: "1px solid var(--border-subtle)", borderRadius: "var(--radius-sm)" }}>
            <Disclosure summary="Advanced overrides (run label, model base URL, API key env var)">
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="run-name-input" className="field-label">
                    Run Name
                  </label>
                  <input
                    id="run-name-input"
                    type="text"
                    className="input mono"
                    value={runName}
                    onChange={(e) => setRunName(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="api-key-env-input" className="field-label">
                    API Key Env Variable
                  </label>
                  <input
                    id="api-key-env-input"
                    type="text"
                    className="input mono"
                    value={apiKeyEnv}
                    onChange={(e) => setApiKeyEnv(e.target.value)}
                  />
                </div>
                <div className="field" style={{ gridColumn: "1 / -1" }}>
                  <label htmlFor="base-url-input" className="field-label">
                    Model Base URL
                  </label>
                  <input
                    id="base-url-input"
                    type="text"
                    className="input mono"
                    value={modelBaseUrl}
                    onChange={(e) => setModelBaseUrl(e.target.value)}
                  />
                </div>
              </div>
            </Disclosure>
          </div>
        </div>

        {/* Execution Plan Summary + Launch CTA */}
        <div
          className="panel panel-padded"
          style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "16px", flexWrap: "wrap" }}
        >
          <div style={{ fontSize: "var(--text-sm)", color: "var(--ink-secondary)" }}>
            <strong style={{ color: "var(--ink-primary)" }}>What will run:</strong>{" "}
            <code className="mono">{harnessType || "harness"}</code> on{" "}
            <code className="mono">{benchmarkType || "benchmark"}</code> (
            {parsedTasks.length > 0 ? parsedTasks.join(", ") : "profile tasks"}) with{" "}
            <code className="mono">{modelId || "model"}</code>. ARIES enforces full isolation gates and cleanup.
          </div>

          <button type="submit" className="btn btn-primary" disabled={submitting || !selectedProfile}>
            <Play size={14} strokeWidth={2} />
            {submitting ? "Launching..." : "Start Experiment"}
          </button>
        </div>
      </form>
    </div>
  );
}

