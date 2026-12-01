import { useEffect, useState } from "react";
import { FileCode2, Lock, ShieldAlert } from "lucide-react";
import type { ArtifactContentResponse, ArtifactRef } from "../../types/api";
import { apiClient } from "../../utils/apiClient";
import { formatBytes } from "../../utils/format";
import { EmptyState } from "../common/EmptyState";
import { ErrorBanner } from "../common/ErrorBanner";

interface ArtifactsTabProps {
  runId: string;
  artifacts: ArtifactRef[];
  initialPath?: string | null;
}

export function ArtifactsTab({ runId, artifacts, initialPath }: ArtifactsTabProps) {
  const [selectedPath, setSelectedPath] = useState<string | null>(initialPath ?? artifacts[0]?.relative_path ?? null);
  const [content, setContent] = useState<ArtifactContentResponse | null>(null);
  const [sensitiveGate, setSensitiveGate] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initialPath) setSelectedPath(initialPath);
  }, [initialPath]);

  const loadArtifact = async (path: string, confirmSensitive: boolean) => {
    setLoading(true);
    setError(null);
    setSensitiveGate(false);
    try {
      const data = await apiClient.getArtifact(runId, path, confirmSensitive);
      setContent(data);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Unable to load artifact";
      if (msg.includes("confirm_sensitive")) {
        setSensitiveGate(true);
        setContent(null);
      } else {
        setError(msg);
      }
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!selectedPath) return;
    void loadArtifact(selectedPath, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runId, selectedPath]);

  if (artifacts.length === 0) {
    return (
      <EmptyState
        icon={<FileCode2 size={22} />}
        title="No run artifacts found"
        description="Artifacts appear under runs/<run-id>/ as ARIES starts preflight, sandboxes, and evaluation."
      />
    );
  }

  return (
    <div style={{ display: "grid", gridTemplateColumns: "310px minmax(0, 1fr)", gap: "16px", alignItems: "start" }}>
      <div className="panel" style={{ maxHeight: "620px", overflowY: "auto" }}>
        <div className="panel-header" style={{ padding: "12px 14px" }}>
          <h3 className="panel-title">Evidence Files ({artifacts.length})</h3>
        </div>
        <div>
          {artifacts.map((art, idx) => {
            const active = art.relative_path === selectedPath;
            return (
              <button
                key={art.relative_path}
                type="button"
                onClick={() => setSelectedPath(art.relative_path)}
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  gap: "8px",
                  width: "100%",
                  textAlign: "left",
                  padding: "9px 14px",
                  border: "none",
                  borderTop: idx === 0 ? "none" : "1px solid var(--border-subtle)",
                  background: active ? "var(--accent-tint)" : "transparent",
                  color: active ? "var(--accent)" : "var(--ink-primary)",
                  cursor: "pointer",
                  fontSize: "var(--text-xs)",
                }}
              >
                <span
                  className="mono"
                  style={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                  title={art.relative_path}
                >
                  {art.sensitive ? <Lock size={11} style={{ marginRight: "5px", verticalAlign: "-1px" }} /> : null}
                  {art.relative_path}
                </span>
                <span className="mono tabular" style={{ color: "var(--ink-muted)", flexShrink: 0 }}>
                  {formatBytes(art.size_bytes)}
                </span>
              </button>
            );
          })}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div className="mono" style={{ fontSize: "var(--text-xs)", fontWeight: 600 }}>
            {selectedPath || "Select an artifact"}
          </div>
          {content ? (
            <span className="mono tabular" style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
              {formatBytes(content.size_bytes)}
            </span>
          ) : null}
        </div>
        <div className="panel-padded">
          {error ? <ErrorBanner message={error} /> : null}
          {sensitiveGate && selectedPath ? (
            <div className="banner banner-warn">
              <ShieldAlert size={18} style={{ flexShrink: 0, marginTop: "2px" }} />
              <div style={{ flex: 1 }}>
                <div style={{ fontWeight: 600 }}>Sensitive raw bridge wire log</div>
                <p style={{ margin: "4px 0 10px", fontSize: "var(--text-xs)" }}>
                  Raw transport logs (<code className="mono">ssh_raw.log</code> /{" "}
                  <code className="mono">grpc_raw.log</code>) contain verbatim wire inputs and are withheld by default.
                </p>
                <button
                  type="button"
                  className="btn btn-sm"
                  onClick={() => void loadArtifact(selectedPath, true)}
                >
                  Reveal raw log content
                </button>
              </div>
            </div>
          ) : loading ? (
            <div className="skeleton-row" style={{ height: "140px" }} />
          ) : content ? (
            <pre className="code-block" style={{ maxHeight: "540px" }}>
              {content.content || "(empty file)"}
            </pre>
          ) : null}
        </div>
      </div>
    </div>
  );
}

