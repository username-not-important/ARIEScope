import { useMemo, useState } from "react";
import type { ResourceSeriesResponse, TimelineEvent } from "../../types/api";
import { formatBytes, formatDuration, formatPercent } from "../../utils/format";
import { buildSegmentedPath, groupResourceSeries, timeExtent } from "../../utils/resources";
import { componentColor } from "../../utils/status";

interface CriticalPathSyncChartProps {
  timeline: TimelineEvent[];
  resources: ResourceSeriesResponse | null;
  onSelectEvent?: (event: TimelineEvent) => void;
}

type MetricMode = "cpu" | "memory";

/**
 * Signature observability visualization: aligns agent model turns, sandbox tool
 * executions, and lifecycle gates directly above synchronized CPU / Memory
 * curves with a shared interactive crosshair scrubber.
 *
 * Honors ARIES measurement semantics: baseline or unavailable samples break
 * the curve and render as hollow markers rather than fabricated zero.
 */
export function CriticalPathSyncChart({
  timeline,
  resources,
  onSelectEvent,
}: CriticalPathSyncChartProps) {
  const [metricMode, setMetricMode] = useState<MetricMode>("cpu");
  const [hoverSec, setHoverSec] = useState<number | null>(null);

  const containerPoints = useMemo(
    () => (resources?.points ?? []).filter((p) => p.gpu === null),
    [resources]
  );
  const seriesList = useMemo(() => groupResourceSeries(containerPoints), [containerPoints]);

  const maxSec = useMemo(() => {
    const resMax = containerPoints.length > 0 ? timeExtent(containerPoints).maxSec : 0;
    const tlMax = timeline.reduce((acc, ev) => {
      const endSec = ((ev.elapsed_ms ?? 0) + (ev.duration_ms ?? 0)) / 1000;
      return Math.max(acc, endSec);
    }, 0);
    return Math.max(1, Math.ceil(Math.max(resMax, tlMax)));
  }, [containerPoints, timeline]);

  const maxMetric = useMemo(() => {
    let peak = 0;
    for (const pt of containerPoints) {
      const val = metricMode === "cpu" ? pt.cpu_percent : pt.memory_usage_bytes;
      if (val !== null && val > peak) peak = val;
    }
    if (peak <= 0) return metricMode === "cpu" ? 100 : 128 * 1024 * 1024;
    return peak * 1.12;
  }, [containerPoints, metricMode]);

  const width = 920;
  const padLeft = 72;
  const padRight = 18;
  const plotW = width - padLeft - padRight;

  // Vertical layout
  const swimTop = 14;
  const laneH = 22;
  const swimH = laneH * 3 + 10; // Model, Sandbox Tools, Lifecycle/Eval
  const chartTop = swimTop + swimH + 22;
  const chartH = 128;
  const totalHeight = chartTop + chartH + 28;

  const xForSec = (sec: number) => padLeft + Math.min(1, Math.max(0, sec / maxSec)) * plotW;
  const yForVal = (val: number) => chartTop + chartH - (Math.min(maxMetric, Math.max(0, val)) / maxMetric) * chartH;

  // Correlated hover readout
  const hoveredInfo = useMemo(() => {
    if (hoverSec === null) return null;
    const readings = seriesList.map((series) => {
      let nearest = series.points[0];
      let bestDist = Infinity;
      for (const pt of series.points) {
        const d = Math.abs(pt.second - hoverSec);
        if (d < bestDist) {
          bestDist = d;
          nearest = pt;
        }
      }
      return {
        component: series.component,
        point: bestDist <= 3 ? nearest : null,
      };
    });

    const activeEvent = timeline.find((ev) => {
      if (ev.elapsed_ms === null) return false;
      const start = ev.elapsed_ms / 1000;
      const end = start + Math.max(0.4, (ev.duration_ms ?? 0) / 1000);
      return hoverSec >= start - 0.5 && hoverSec <= end + 0.5;
    });

    return { sec: hoverSec, readings, activeEvent };
  }, [hoverSec, seriesList, timeline]);

  const ticks = useMemo(() => {
    const count = 5;
    return Array.from({ length: count + 1 }, (_, i) => Math.round((maxSec / count) * i));
  }, [maxSec]);

  return (
    <div className="panel" style={{ marginBottom: "18px" }}>
      <div className="panel-header">
        <div>
          <h3 className="panel-title">Synchronized Trajectory &amp; Resource Profile</h3>
          <div style={{ fontSize: "var(--text-xs)", color: "var(--ink-secondary)", marginTop: "2px" }}>
            Hover along the timeline to align model turns, sandbox tool calls, and container pressure.
          </div>
        </div>

        <div className="filter-group">
          <button
            type="button"
            className={`chip ${metricMode === "cpu" ? "active" : ""}`}
            onClick={() => setMetricMode("cpu")}
          >
            CPU %
          </button>
          <button
            type="button"
            className={`chip ${metricMode === "memory" ? "active" : ""}`}
            onClick={() => setMetricMode("memory")}
          >
            Memory
          </button>
        </div>
      </div>

      <div style={{ padding: "12px 16px 14px" }}>
        {resources?.status === "unsupported" ? (
          <div className="banner banner-warn" style={{ marginBottom: "12px" }}>
            Resource monitoring was marked <strong>unsupported</strong> on this substrate (
            {resources.reason || "capability absent"}). Timeline events remain visible below without
            fabricated resource zeros.
          </div>
        ) : null}

        <svg
          viewBox={`0 0 ${width} ${totalHeight}`}
          style={{ width: "100%", height: "auto", display: "block", userSelect: "none" }}
          onMouseMove={(e) => {
            const rect = e.currentTarget.getBoundingClientRect();
            const relX = ((e.clientX - rect.left) / rect.width) * width;
            if (relX < padLeft || relX > width - padRight) {
              setHoverSec(null);
              return;
            }
            const sec = ((relX - padLeft) / plotW) * maxSec;
            setHoverSec(sec);
          }}
          onMouseLeave={() => setHoverSec(null)}
        >
          {/* Vertical time gridlines */}
          {ticks.map((sec) => {
            const x = xForSec(sec);
            return (
              <g key={sec}>
                <line
                  x1={x}
                  y1={swimTop}
                  x2={x}
                  y2={chartTop + chartH}
                  stroke="#e7e2d8"
                  strokeDasharray="2 3"
                />
                <text
                  x={x}
                  y={totalHeight - 6}
                  textAnchor="middle"
                  fill="#647082"
                  fontSize="11"
                  fontFamily="var(--font-mono)"
                >
                  {sec}s
                </text>
              </g>
            );
          })}

          {/* Swimlane Labels & Track Guides */}
          {[
            { idx: 0, label: "Model", color: "#245f8c" },
            { idx: 1, label: "Tools", color: "#c06a1b" },
            { idx: 2, label: "Gates", color: "#5a4ba3" },
          ].map((lane) => {
            const y = swimTop + lane.idx * laneH + laneH / 2;
            return (
              <g key={lane.label}>
                <text
                  x={padLeft - 10}
                  y={y + 4}
                  textAnchor="end"
                  fill="#4a5565"
                  fontSize="11"
                  fontWeight={500}
                >
                  {lane.label}
                </text>
                <line
                  x1={padLeft}
                  y1={y}
                  x2={width - padRight}
                  y2={y}
                  stroke="#ece8df"
                  strokeWidth={1}
                />
              </g>
            );
          })}

          {/* Swimlane Events */}
          {timeline.map((ev) => {
            if (ev.elapsed_ms === null) return null;
            const startSec = ev.elapsed_ms / 1000;
            const x1 = xForSec(startSec);
            const durSec = Math.max(0, (ev.duration_ms ?? 0) / 1000);
            const x2 = Math.max(x1 + 4, xForSec(startSec + durSec));

            let laneIdx = 2;
            let fill = "#5a4ba3";
            if (ev.phase === "model") {
              laneIdx = 0;
              fill = "#245f8c";
            } else if (ev.phase === "tool") {
              laneIdx = 1;
              fill = ev.status === "error" ? "#b42f26" : "#c06a1b";
            } else if (ev.phase === "evaluation") {
              laneIdx = 2;
              fill = ev.status === "error" ? "#b42f26" : "#5a4ba3";
            } else {
              laneIdx = 2;
              fill = "#0f6d6e";
            }
            const y = swimTop + laneIdx * laneH + 5;

            return (
              <rect
                key={ev.id}
                x={x1}
                y={y}
                width={Math.max(4, x2 - x1)}
                height={12}
                rx={2.5}
                fill={fill}
                fillOpacity={0.86}
                style={{ cursor: onSelectEvent ? "pointer" : "default" }}
                onClick={() => onSelectEvent?.(ev)}
              >
                <title>
                  {ev.title} ({startSec.toFixed(1)}s{ev.duration_ms ? `, ${formatDuration(ev.duration_ms)}` : ""})
                </title>
              </rect>
            );
          })}

          {/* Divider between swimlane and telemetry chart */}
          <line x1={padLeft} y1={chartTop - 10} x2={width - padRight} y2={chartTop - 10} stroke="#dcd6c9" />

          {/* Resource Y-axis guide */}
          {[0, 0.5, 1].map((frac) => {
            const val = maxMetric * frac;
            const y = yForVal(val);
            return (
              <g key={frac}>
                <line x1={padLeft} y1={y} x2={width - padRight} y2={y} stroke="#ece8df" />
                <text
                  x={padLeft - 10}
                  y={y + 4}
                  textAnchor="end"
                  fill="#647082"
                  fontSize="10.5"
                  fontFamily="var(--font-mono)"
                >
                  {metricMode === "cpu" ? `${val.toFixed(0)}%` : formatBytes(val)}
                </text>
              </g>
            );
          })}

          {/* Segmented Resource Curves (breaks on null baseline/gaps) */}
          {seriesList.map((series) => {
            const color = componentColor(series.component);
            const mapped = series.points.map((pt) => {
              const rawVal = metricMode === "cpu" ? pt.cpu_percent : pt.memory_usage_bytes;
              return {
                x: xForSec(pt.second),
                y: rawVal === null ? null : yForVal(rawVal),
                pt,
              };
            });
            const d = buildSegmentedPath(mapped);
            return (
              <g key={series.key}>
                {d ? (
                  <path
                    d={d}
                    fill="none"
                    stroke={color}
                    strokeWidth={2}
                    strokeLinejoin="round"
                    strokeLinecap="round"
                  />
                ) : null}
                {/* Mark baseline samples explicitly with hollow dots at chart floor */}
                {metricMode === "cpu"
                  ? series.points
                      .filter((pt) => pt.is_cpu_baseline)
                      .map((pt) => (
                        <circle
                          key={`${series.key}-base-${pt.sequence}`}
                          cx={xForSec(pt.second)}
                          cy={chartTop + chartH - 3}
                          r={3.5}
                          fill="#ffffff"
                          stroke={color}
                          strokeWidth={1.6}
                        >
                          <title>
                            {series.component} initial CPU baseline at {pt.second}s (rate pending; not zero)
                          </title>
                        </circle>
                      ))
                  : null}
              </g>
            );
          })}

          {/* Synchronized Hover Crosshair */}
          {hoverSec !== null ? (
            <line
              x1={xForSec(hoverSec)}
              y1={swimTop}
              x2={xForSec(hoverSec)}
              y2={chartTop + chartH}
              stroke="#17202a"
              strokeWidth={1.2}
              strokeDasharray="3 3"
              pointerEvents="none"
            />
          ) : null}
        </svg>

        {/* Legend & Correlated Hover Readout Strip */}
        <div
          style={{
            marginTop: "10px",
            paddingTop: "10px",
            borderTop: "1px solid var(--border-subtle)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "14px",
            flexWrap: "wrap",
            fontSize: "var(--text-xs)",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: "14px", flexWrap: "wrap" }}>
            {seriesList.map((s) => (
              <span key={s.key} style={{ display: "inline-flex", alignItems: "center", gap: "6px" }}>
                <span
                  style={{
                    width: "10px",
                    height: "3px",
                    borderRadius: "2px",
                    background: componentColor(s.component),
                    display: "inline-block",
                  }}
                />
                <span style={{ fontWeight: 500 }}>{s.component}</span>
                {s.substrate ? (
                  <span className="mono" style={{ color: "var(--ink-muted)" }}>
                    ({s.substrate})
                  </span>
                ) : null}
              </span>
            ))}
            {metricMode === "cpu" && seriesList.length > 0 ? (
              <span style={{ display: "inline-flex", alignItems: "center", gap: "5px", color: "var(--ink-muted)" }}>
                <span
                  style={{
                    width: "7px",
                    height: "7px",
                    borderRadius: "50%",
                    border: "1.5px solid var(--ink-secondary)",
                    background: "#ffffff",
                    display: "inline-block",
                  }}
                />
                CPU baseline (rate unavailable)
              </span>
            ) : null}
          </div>

          <div className="mono tabular" style={{ color: "var(--ink-primary)" }}>
            {hoveredInfo ? (
              <span>
                t={hoveredInfo.sec.toFixed(1)}s
                {hoveredInfo.readings.map((r) => {
                  if (!r.point) return ` · ${r.component}: n/a`;
                  if (metricMode === "cpu") {
                    return r.point.is_cpu_baseline
                      ? ` · ${r.component}: baseline`
                      : ` · ${r.component}: ${formatPercent(r.point.cpu_percent)}`;
                  }
                  return ` · ${r.component}: ${formatBytes(r.point.memory_usage_bytes)}`;
                })}
                {hoveredInfo.activeEvent ? ` · ${hoveredInfo.activeEvent.title.slice(0, 48)}` : ""}
              </span>
            ) : (
              <span style={{ color: "var(--ink-muted)" }}>
                {containerPoints.length} samples · {timeline.length} events
              </span>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

