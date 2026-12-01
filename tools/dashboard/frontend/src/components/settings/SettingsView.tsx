import { useCallback, useEffect, useState } from "react";
import { Activity, CheckCircle2, KeyRound, Plus, Settings2, Star, Trash2 } from "lucide-react";
import type { LLMSetting, LLMTestResponse } from "../../types/api";
import { apiClient } from "../../utils/apiClient";
import { formatTimestamp } from "../../utils/format";
import { EmptyState } from "../common/EmptyState";
import { ErrorBanner } from "../common/ErrorBanner";
import { SkeletonRows } from "../common/SkeletonRows";
import { StatusBadge } from "../common/StatusBadge";

export function SettingsView() {
  const [items, setItems] = useState<LLMSetting[]>([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testingId, setTestingId] = useState<string | null>(null);
  const [testingForm, setTestingForm] = useState(false);
  const [testResult, setTestResult] = useState<LLMTestResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Form state (blank id = creating new)
  const [editingId, setEditingId] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKeyEnv, setApiKeyEnv] = useState("");
  const [defaultModel, setDefaultModel] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [isDefault, setIsDefault] = useState(true);

  const loadSettings = useCallback(async () => {
    try {
      setError(null);
      const data = await apiClient.listLLMSettings();
      setItems(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load LLM settings");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadSettings();
  }, [loadSettings]);

  const resetForm = () => {
    setEditingId(null);
    setName("");
    setBaseUrl("");
    setApiKeyEnv("");
    setDefaultModel("");
    setApiKey("");
    setIsDefault(items.length === 0);
  };

  const startEdit = (item: LLMSetting) => {
    setEditingId(item.id);
    setName(item.name);
    setBaseUrl(item.base_url);
    setApiKeyEnv(item.api_key_env);
    setDefaultModel(item.default_model || "");
    setApiKey("");
    setIsDefault(item.is_default);
    setNotice(null);
  };

  const applyPreset = (preset: "gapgpt" | "deepseek" | "local") => {
    setEditingId(null);
    if (preset === "gapgpt") {
      setName("gapgpt");
      setBaseUrl("https://api.gapgpt.ir/v1");
      setApiKeyEnv("GAPGPT_API_KEY");
      setDefaultModel("gpt-4o-mini");
    } else if (preset === "deepseek") {
      setName("deepseek");
      setBaseUrl("https://api.deepseek.com/v1");
      setApiKeyEnv("DEEPSEEK_API_KEY");
      setDefaultModel("deepseek-chat");
    } else {
      setName("local-vllm");
      setBaseUrl("http://127.0.0.1:8000/v1");
      setApiKeyEnv("OPENAI_API_KEY");
      setDefaultModel("");
    }
    setApiKey("");
    setIsDefault(true);
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const payload = {
        name: name.trim(),
        base_url: baseUrl.trim(),
        api_key_env: apiKeyEnv.trim(),
        default_model: defaultModel.trim() || undefined,
        api_key: apiKey.trim() || undefined,
        is_default: isDefault,
      };
      const saved = editingId
        ? await apiClient.updateLLMSetting(editingId, payload)
        : await apiClient.createLLMSetting(payload);
      setNotice(
        `Saved "${saved.name}" (${saved.base_url}) to Postgres${
          saved.has_api_key ? ` with encrypted key ${saved.api_key_masked}` : ""
        }.`
      );
      resetForm();
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save LLM setting");
    } finally {
      setSaving(false);
    }
  };

  const handleSetDefault = async (item: LLMSetting) => {
    setError(null);
    try {
      await apiClient.setDefaultLLMSetting(item.id);
      setNotice(`Set "${item.name}" as the default LLM endpoint.`);
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to set default");
    }
  };

  const handleDelete = async (item: LLMSetting) => {
    if (!window.confirm(`Delete saved LLM endpoint "${item.name}"?`)) return;
    setError(null);
    try {
      await apiClient.deleteLLMSetting(item.id);
      if (editingId === item.id) resetForm();
      setNotice(`Deleted "${item.name}" from Postgres.`);
      await loadSettings();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete setting");
    }
  };

  const handleTestSaved = async (item: LLMSetting) => {
    setTestingId(item.id);
    setTestResult(null);
    setError(null);
    try {
      const res = await apiClient.testSavedLLMSetting(item.id);
      setTestResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to test endpoint");
    } finally {
      setTestingId(null);
    }
  };

  const handleTestForm = async () => {
    setTestingForm(true);
    setTestResult(null);
    setError(null);
    try {
      const res = await apiClient.testLLMPayload({
        base_url: baseUrl.trim(),
        api_key: apiKey.trim() || undefined,
        default_model: defaultModel.trim() || undefined,
        setting_id: editingId || undefined,
      });
      setTestResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to test endpoint");
    } finally {
      setTestingForm(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings</h1>
          <p className="page-subtitle">
            Store LLM Base URLs and API keys in the dashboard&apos;s Postgres database. Keys are Fernet-encrypted at rest
            using a local <code className="mono">0600</code> key and injected strictly into the{" "}
            <code className="mono">bin/aries</code> child environment at launch—never written to profiles or logs.
          </p>
        </div>
      </div>

      {notice ? (
        <div className="banner banner-ok" style={{ marginBottom: "16px" }}>
          <CheckCircle2 size={17} style={{ flexShrink: 0, marginTop: "2px" }} />
          <div style={{ flex: 1 }}>{notice}</div>
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setNotice(null)}>
            Dismiss
          </button>
        </div>
      ) : null}

      {error ? <ErrorBanner message={error} onRetry={() => void loadSettings()} /> : null}

      {testResult ? (
        <div
          className={`banner ${testResult.ok ? "banner-ok" : "banner-err"}`}
          style={{ marginBottom: "16px" }}
        >
          <Activity size={17} style={{ flexShrink: 0, marginTop: "2px" }} />
          <div style={{ flex: 1 }}>
            <div style={{ fontWeight: 600 }}>
              {testResult.ok ? "Endpoint Test Passed" : `Endpoint Test Failed (${testResult.category})`}
            </div>
            <div style={{ fontSize: "var(--text-xs)", marginTop: "2px" }}>{testResult.detail}</div>
          </div>
          <button type="button" className="btn btn-sm btn-ghost" onClick={() => setTestResult(null)}>
            Dismiss
          </button>
        </div>
      ) : null}

      <div className="settings-grid">
        {/* Saved Endpoints Table */}
        <div>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginBottom: "10px" }}>
            <h2 className="section-heading" style={{ margin: 0 }}>
              Configured LLM Endpoints
            </h2>
            {editingId ? (
              <button type="button" className="btn btn-sm" onClick={resetForm}>
                <Plus size={13} /> New Endpoint
              </button>
            ) : null}
          </div>

          {loading ? (
            <SkeletonRows rows={3} />
          ) : items.length === 0 ? (
            <EmptyState
              icon={<Settings2 size={22} />}
              title="No LLM endpoints saved in Postgres yet"
              description="Save a Base URL and API key on the right so ARIES runs automatically pick up credentials without pasting your key every time."
            />
          ) : (
            <div className="panel">
              <div className="data-table-wrap">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th>Endpoint</th>
                      <th>Env Var</th>
                      <th>API Key</th>
                      <th style={{ width: "120px" }} />
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((item) => (
                      <tr key={item.id}>
                        <td>
                          <div style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                            <span style={{ fontWeight: 600 }}>{item.name}</span>
                            {item.is_default ? <StatusBadge status="ok" label="Default" /> : null}
                          </div>
                          <div className="mono" style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                            {item.base_url}
                          </div>
                          {item.default_model ? (
                            <div className="mono" style={{ fontSize: "0.72rem", color: "var(--ink-muted)" }}>
                              model: {item.default_model}
                            </div>
                          ) : null}
                        </td>
                        <td className="mono" style={{ fontSize: "var(--text-xs)" }}>
                          {item.api_key_env}
                        </td>
                        <td>
                          {item.has_api_key ? (
                            <span className="status-badge status-ok mono">
                              {item.api_key_masked || "Stored"}
                            </span>
                          ) : (
                            <span className="status-badge status-warn">No key</span>
                          )}
                          {item.updated_at ? (
                            <div style={{ fontSize: "0.7rem", color: "var(--ink-muted)", marginTop: "3px" }}>
                              {formatTimestamp(item.updated_at)}
                            </div>
                          ) : null}
                        </td>
                        <td style={{ whiteSpace: "nowrap" }}>
                          <div style={{ display: "inline-flex", gap: "4px" }}>
                            <button
                              type="button"
                              className="btn btn-sm"
                              disabled={testingId === item.id}
                              onClick={() => void handleTestSaved(item)}
                            >
                              <Activity size={12} />
                              {testingId === item.id ? "Testing..." : "Test"}
                            </button>
                            <button type="button" className="btn btn-sm" onClick={() => startEdit(item)}>
                              Edit
                            </button>
                            {!item.is_default ? (
                              <button
                                type="button"
                                className="btn btn-sm btn-ghost"
                                title="Set as default endpoint"
                                onClick={() => void handleSetDefault(item)}
                              >
                                <Star size={13} />
                              </button>
                            ) : null}
                            <button
                              type="button"
                              className="btn btn-sm btn-ghost"
                              title="Delete endpoint"
                              style={{ color: "var(--err)" }}
                              onClick={() => void handleDelete(item)}
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>

        {/* Create / Edit Form */}
        <form onSubmit={handleSave} className="panel panel-padded" style={{ display: "flex", flexDirection: "column", gap: "14px" }}>
          <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", flexWrap: "wrap" }}>
            <h2 className="panel-title">
              {editingId ? `Edit "${name}"` : "Add LLM Endpoint"}
            </h2>
            {!editingId ? (
              <div className="filter-group">
                <button type="button" className="chip" onClick={() => applyPreset("gapgpt")}>
                  GapGPT
                </button>
                <button type="button" className="chip" onClick={() => applyPreset("deepseek")}>
                  DeepSeek
                </button>
                <button type="button" className="chip" onClick={() => applyPreset("local")}>
                  Local vLLM
                </button>
              </div>
            ) : null}
          </div>

          <div className="field">
            <label htmlFor="llm-name" className="field-label">
              Configuration Name
            </label>
            <input
              id="llm-name"
              type="text"
              required
              className="input mono"
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder="gapgpt"
            />
          </div>

          <div className="field">
            <label htmlFor="llm-base-url" className="field-label">
              LLM Base URL
            </label>
            <input
              id="llm-base-url"
              type="url"
              required
              className="input mono"
              value={baseUrl}
              onChange={(e) => setBaseUrl(e.target.value)}
              placeholder="https://api.gapgpt.ir/v1"
            />
          </div>

          <div className="form-grid">
            <div className="field">
              <label htmlFor="llm-env" className="field-label">
                API Key Env Variable
              </label>
              <input
                id="llm-env"
                type="text"
                required
                className="input mono"
                value={apiKeyEnv}
                onChange={(e) => setApiKeyEnv(e.target.value)}
                placeholder="GAPGPT_API_KEY"
              />
              <span className="field-hint">Must match the profile&apos;s <code className="mono">api_key_env</code>.</span>
            </div>

            <div className="field">
              <label htmlFor="llm-model" className="field-label">
                Default Model ID (optional)
              </label>
              <input
                id="llm-model"
                type="text"
                className="input mono"
                value={defaultModel}
                onChange={(e) => setDefaultModel(e.target.value)}
                placeholder="gpt-4o-mini"
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="llm-api-key" className="field-label">
              <span style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
                <KeyRound size={12} />
                {editingId ? "Replace API Key (leave blank to keep existing key)" : "API Key"}
              </span>
            </label>
            <input
              id="llm-api-key"
              type="password"
              autoComplete="off"
              className="input mono"
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={editingId ? "Leave blank to keep stored encrypted key" : "sk-..."}
            />
          </div>

          <label style={{ display: "inline-flex", alignItems: "center", gap: "8px", fontSize: "var(--text-sm)", cursor: "pointer" }}>
            <input
              type="checkbox"
              checked={isDefault}
              onChange={(e) => setIsDefault(e.target.checked)}
            />
            <span>Set as default LLM endpoint for new runs</span>
          </label>

          <div style={{ display: "flex", gap: "8px", justifyContent: "flex-end", marginTop: "4px", flexWrap: "wrap" }}>
            <button
              type="button"
              className="btn"
              disabled={testingForm || !baseUrl.trim()}
              onClick={() => void handleTestForm()}
            >
              <Activity size={13} />
              {testingForm ? "Testing..." : "Test Connection"}
            </button>
            {editingId ? (
              <button type="button" className="btn" onClick={resetForm}>
                Cancel
              </button>
            ) : null}
            <button type="submit" className="btn btn-primary" disabled={saving}>
              {saving ? "Saving..." : editingId ? "Update Endpoint" : "Save to Postgres"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
