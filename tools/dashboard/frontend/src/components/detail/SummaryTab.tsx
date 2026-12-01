import { FileText } from "lucide-react";
import type { EvaluationDetail, RunDetail, TaskOutcomeSummary } from "../../types/api";
import { formatDuration } from "../../utils/format";
import { buildPlainLanguageVerdict } from "../../utils/status";
import { Disclosure } from "../common/Disclosure";
import { StatusBadge } from "../common/StatusBadge";
import { PhaseBreakdownBar } from "../visualizations/PhaseBreakdownBar";

interface SummaryTabProps {
  detail: RunDetail;
  task: TaskOutcomeSummary | null;
  evaluation: EvaluationDetail | null;
  phases: Record<string, number>;
  onJumpToArtifact: (relativePath: string) => void;
}

export function SummaryTab({
  detail,
  task,
  evaluation,
  phases,
  onJumpToArtifact,
}: SummaryTabProps) {
  const verdict = buildPlainLanguageVerdict(detail.summary, task);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "18px" }}>
      {/* Plain-language verdict */}
      <div className={`banner banner-${verdict.tone === "neutral" ? "info" : verdict.tone}`}>
        <div style={{ flex: 1 }}>
          <div style={{ fontWeight: 600, fontSize: "var(--text-base)" }}>{verdict.headline}</div>
          <p style={{ margin: "4px 0 0", fontSize: "var(--text-sm)", maxWidth: "74ch" }}>{verdict.detail}</p>
        </div>
      </div>

      {/* Critical-path wall-clock breakdown */}
      <div className="panel panel-padded">
        <div style={{ fontWeight: 600, fontSize: "var(--text-sm)", marginBottom: "10px" }}>
          Where time was spent
        </div>
        <PhaseBreakdownBar phases={phases} />
      </div>

      {/* Agent Final Response */}
      {task ? (
        <div className="panel">
          <div className="panel-header">
            <h3 className="panel-title">Agent Final Response</h3>
            <div className="filter-group">
              <StatusBadge status={task.harness_status} />
              <button
                type="button"
                className="btn btn-sm btn-ghost"
                onClick={() => onJumpToArtifact(`${task.task_id}/harness/agent-result.json`)}
              >
                <FileText size={13} />
                Raw harness output
              </button>
            </div>
          </div>
          <div className="panel-padded">
            {task.final_response ? (
              <pre
                style={{
                  margin: 0,
                  whiteSpace: "pre-wrap",
                  fontFamily: "var(--font-sans)",
                  fontSize: "var(--text-sm)",
                  lineHeight: 1.6,
                  maxWidth: "75ch",
                  color: "var(--ink-primary)",
                }}
              >
                {task.final_response}
              </pre>
            ) : (
              <div style={{ fontSize: "var(--text-sm)", color: "var(--ink-muted)" }}>
                No final response recorded for this task.
              </div>
            )}
          </div>
        </div>
      ) : null}

      {/* Independent Verifier Checks */}
      {evaluation ? (
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Independent Verifier Checks</h3>
              <div style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)", marginTop: "2px" }}>
                Scored after confirmed harness stop and bridge revocation.
              </div>
            </div>
            <div className="filter-group">
              <StatusBadge
                status={evaluation.status}
                label={evaluation.reward !== null ? `Reward: ${evaluation.reward}` : evaluation.status}
              />
              {task ? (
                <button
                  type="button"
                  className="btn btn-sm btn-ghost"
                  onClick={() => onJumpToArtifact(`${task.task_id}/evaluation/stdout.log`)}
                >
                  <FileText size={13} />
                  Verifier log
                </button>
              ) : null}
            </div>
          </div>

          {evaluation.checks.length > 0 ? (
            <div className="data-table-wrap">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Check</th>
                    <th>Status</th>
                    <th className="tabular">Duration</th>
                    <th>Diagnostic</th>
                  </tr>
                </thead>
                <tbody>
                  {evaluation.checks.map((chk, idx) => (
                    <tr key={`${chk.name}-${idx}`}>
                      <td className="mono" style={{ fontSize: "var(--text-xs)" }}>
                        {chk.name}
                      </td>
                      <td>
                        <StatusBadge status={chk.status} />
                      </td>
                      <td className="mono tabular">{formatDuration(chk.duration_ms)}</td>
                      <td style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)" }}>
                        {chk.message || "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="panel-padded" style={{ fontSize: "var(--text-sm)", color: "var(--ink-muted)" }}>
              No CTRF structured check rows were recorded. Expand the verifier output below to inspect raw scoring logs.
            </div>
          )}

          {evaluation.stdout_preview || evaluation.stderr_preview ? (
            <Disclosure summary="Inspect verifier stdout / stderr output">
              {evaluation.stdout_preview ? (
                <div style={{ marginBottom: evaluation.stderr_preview ? "12px" : 0 }}>
                  <div style={{ fontSize: "var(--text-xs)", fontWeight: 600, marginBottom: "6px" }}>stdout</div>
                  <pre className="code-block">{evaluation.stdout_preview}</pre>
                </div>
              ) : null}
              {evaluation.stderr_preview ? (
                <div>
                  <div style={{ fontSize: "var(--text-xs)", fontWeight: 600, marginBottom: "6px" }}>stderr</div>
                  <pre className="code-block">{evaluation.stderr_preview}</pre>
                </div>
              ) : null}
            </Disclosure>
          ) : null}
        </div>
      ) : null}

      {/* Live Validation Preflight Detail */}
      {detail.live_validation ? (
        <div className="panel">
          <Disclosure summary="Model preflight validation record (live-validation.json)">
            <pre className="code-block">{JSON.stringify(detail.live_validation, null, 2)}</pre>
          </Disclosure>
        </div>
      ) : null}
    </div>
  );
}

