import { formatDuration } from "../../utils/format";

interface PhaseBreakdownBarProps {
  phases: Record<string, number>;
}

const SEGMENTS: Array<{ key: string; label: string; color: string }> = [
  { key: "infra_startup", label: "Infra startup", color: "var(--series-bridge)" },
  { key: "model_and_harness_overhead", label: "Model & harness", color: "var(--series-harness)" },
  { key: "sandbox_tools", label: "Sandbox tools", color: "var(--series-sandbox)" },
  { key: "evaluation", label: "Evaluation", color: "var(--series-eval)" },
  { key: "infra_cleanup", label: "Cleanup", color: "var(--series-cleanup)" },
];

export function PhaseBreakdownBar({ phases }: PhaseBreakdownBarProps) {
  const activeSegments = SEGMENTS.filter((seg) => (phases[seg.key] ?? 0) > 0);
  const total = activeSegments.reduce((acc, seg) => acc + (phases[seg.key] ?? 0), 0);

  if (total <= 0) {
    return (
      <div style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
        Phase duration breakdown unavailable for this run.
      </div>
    );
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <div
        role="img"
        aria-label="Critical-path wall-clock time breakdown"
        style={{
          display: "flex",
          height: "10px",
          borderRadius: "var(--radius-pill)",
          overflow: "hidden",
          background: "var(--bg-surface-alt)",
          gap: "1px",
        }}
      >
        {activeSegments.map((seg) => {
          const val = phases[seg.key] ?? 0;
          const pct = Math.max(1.5, (val / total) * 100);
          return (
            <div
              key={seg.key}
              title={`${seg.label}: ${formatDuration(val)} (${((val / total) * 100).toFixed(1)}%)`}
              style={{
                width: `${pct}%`,
                background: seg.color,
              }}
            />
          );
        })}
      </div>

      <div style={{ display: "flex", flexWrap: "wrap", gap: "14px", fontSize: "var(--text-xs)" }}>
        {activeSegments.map((seg) => {
          const val = phases[seg.key] ?? 0;
          const pct = ((val / total) * 100).toFixed(0);
          return (
            <span
              key={seg.key}
              style={{ display: "inline-flex", alignItems: "center", gap: "6px", color: "var(--ink-secondary)" }}
            >
              <span
                style={{
                  width: "8px",
                  height: "8px",
                  borderRadius: "2px",
                  background: seg.color,
                  display: "inline-block",
                }}
              />
              <span>{seg.label}</span>
              <span className="mono tabular" style={{ color: "var(--ink-primary)", fontWeight: 500 }}>
                {formatDuration(val)} ({pct}%)
              </span>
            </span>
          );
        })}
      </div>
    </div>
  );
}

