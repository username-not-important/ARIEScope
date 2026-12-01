import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Link2, Terminal } from "lucide-react";
import type { TimelineEvent } from "../../types/api";
import { formatDuration, formatTimeOnly } from "../../utils/format";
import { PHASE_META } from "../../utils/status";
import { EmptyState } from "../common/EmptyState";
import { StatusBadge } from "../common/StatusBadge";

interface TrajectoryTabProps {
  events: TimelineEvent[];
  focusedEventId?: string | null;
}

const FILTER_OPTIONS: Array<{ id: string; label: string }> = [
  { id: "all", label: "All activity" },
  { id: "commands", label: "Commands" },
  { id: "model", label: "Model calls" },
  { id: "errors", label: "Errors" },
  { id: "checks", label: "Verifier checks" },
  { id: "lifecycle", label: "Lifecycle" },
];

export function TrajectoryTab({ events, focusedEventId }: TrajectoryTabProps) {
  const [activeFilter, setActiveFilter] = useState("all");
  const [search, setSearch] = useState("");
  const [expandedIds, setExpandedIds] = useState<Set<string>>(
    () => new Set(focusedEventId ? [focusedEventId] : [])
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return events.filter((ev) => {
      if (activeFilter === "commands" && ev.phase !== "tool") return false;
      if (activeFilter === "model" && ev.phase !== "model") return false;
      if (activeFilter === "errors" && ev.status !== "error") return false;
      if (activeFilter === "checks" && ev.phase !== "evaluation") return false;
      if (activeFilter === "lifecycle" && ev.source !== "aries.log") return false;
      if (q) {
        const hay = `${ev.title} ${ev.summary ?? ""} ${JSON.stringify(ev.details)}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [events, activeFilter, search]);

  const toggleExpand = (id: string) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
      <div className="filter-bar" style={{ marginBottom: 0 }}>
        <div className="filter-group">
          {FILTER_OPTIONS.map((opt) => (
            <button
              key={opt.id}
              type="button"
              className={`chip ${activeFilter === opt.id ? "active" : ""}`}
              onClick={() => setActiveFilter(opt.id)}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <input
          type="search"
          className="input"
          aria-label="Search timeline events"
          placeholder="Search commands, messages, errors..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          style={{ width: "260px" }}
        />
      </div>

      {filtered.length === 0 ? (
        <EmptyState
          icon={<Terminal size={22} />}
          title="No matching trajectory events"
          description="Try clearing the active filter or search term to inspect all recorded messages, sandbox calls, and lifecycle gates."
        />
      ) : (
        <div className="panel">
          {filtered.map((ev, index) => {
            const expanded = expandedIds.has(ev.id) || ev.id === focusedEventId;
            const meta = PHASE_META[ev.phase] ?? { label: ev.phase, color: "#4a5565" };
            return (
              <div
                key={ev.id}
                style={{
                  borderTop: index === 0 ? "none" : "1px solid var(--border-subtle)",
                }}
              >
                <button
                  type="button"
                  className="disclosure-trigger"
                  aria-expanded={expanded}
                  onClick={() => toggleExpand(ev.id)}
                  style={{ padding: "11px 16px" }}
                >
                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "18px 72px 88px minmax(0, 1fr) auto",
                      alignItems: "center",
                      gap: "12px",
                      width: "100%",
                    }}
                  >
                    <span style={{ color: "var(--ink-muted)", display: "inline-flex" }}>
                      {expanded ? <ChevronDown size={15} /> : <ChevronRight size={15} />}
                    </span>
                    <span className="mono tabular" style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
                      {ev.elapsed_ms !== null ? `+${(ev.elapsed_ms / 1000).toFixed(1)}s` : formatTimeOnly(ev.timestamp)}
                    </span>
                    <span
                      style={{
                        fontSize: "var(--text-xs)",
                        fontWeight: 600,
                        color: meta.color,
                        whiteSpace: "nowrap",
                      }}
                    >
                      {meta.label}
                    </span>
                    <div style={{ minWidth: 0 }}>
                      <div
                        style={{
                          fontWeight: 500,
                          color: "var(--ink-primary)",
                          overflow: "hidden",
                          textOverflow: "ellipsis",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {ev.title}
                      </div>
                      {ev.summary ? (
                        <div
                          style={{
                            fontSize: "var(--text-xs)",
                            color: "var(--ink-secondary)",
                            overflow: "hidden",
                            textOverflow: "ellipsis",
                            whiteSpace: "nowrap",
                            marginTop: "1px",
                          }}
                        >
                          {ev.summary}
                        </div>
                      ) : null}
                    </div>
                    <div style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
                      {ev.tool_call_id ? (
                        <span
                          className="mono"
                          title={`Exact gRPC correlation: ${ev.tool_call_id}`}
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: "4px",
                            fontSize: "0.7rem",
                            color: "var(--accent)",
                          }}
                        >
                          <Link2 size={12} />
                          linked
                        </span>
                      ) : null}
                      {ev.duration_ms !== null ? (
                        <span className="mono tabular" style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
                          {formatDuration(ev.duration_ms)}
                        </span>
                      ) : null}
                      <StatusBadge status={ev.status} />
                    </div>
                  </div>
                </button>

                {expanded ? (
                  <div className="disclosure-body">
                    <div
                      style={{
                        display: "flex",
                        flexWrap: "wrap",
                        gap: "14px",
                        fontSize: "var(--text-xs)",
                        color: "var(--ink-secondary)",
                        marginBottom: "10px",
                      }}
                    >
                      <span>
                        Source: <code className="mono">{ev.source}</code>
                      </span>
                      <span>
                        Timestamp: <code className="mono">{ev.timestamp || "—"}</code>
                      </span>
                      {ev.correlation_mode ? (
                        <span>
                          Correlation: <code className="mono">{ev.correlation_mode}</code>
                        </span>
                      ) : null}
                      {ev.tool_call_id ? (
                        <span>
                          tool_call_id: <code className="mono">{ev.tool_call_id}</code>
                        </span>
                      ) : null}
                    </div>
                    <pre className="code-block">{JSON.stringify(ev.details, null, 2)}</pre>
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

