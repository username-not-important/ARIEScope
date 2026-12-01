import { useMemo } from "react";
import type { ResourceSeriesResponse } from "../../types/api";
import { formatBytes } from "../../utils/format";
import { buildSegmentedPath, groupResourceSeries, timeExtent } from "../../utils/resources";
import { componentColor } from "../../utils/status";

interface ResourceSeriesChartProps {
  series: ResourceSeriesResponse;
  metric: "cpu" | "memory" | "gpu";
  title: string;
}

export function ResourceSeriesChart({ series, metric, title }: ResourceSeriesChartProps) {
  const filteredPoints = useMemo(
    () =>
      metric === "gpu"
        ? series.points.filter((p) => p.gpu !== null)
        : series.points.filter((p) => p.gpu === null),
    [series.points, metric]
  );

  const grouped = useMemo(() => groupResourceSeries(filteredPoints), [filteredPoints]);
  const { minSec, maxSec } = useMemo(() => timeExtent(filteredPoints), [filteredPoints]);

  if (filteredPoints.length === 0) {
    return (
      <div className="panel panel-padded">
        <div style={{ fontWeight: 600, fontSize: "var(--text-sm)", marginBottom: "4px" }}>{title}</div>
        <div style={{ fontSize: "var(--text-xs)", color: "var(--ink-muted)" }}>
          No {metric.toUpperCase()} observations recorded in this scope.
        </div>
      </div>
    );
  }

  let peak = 0;
  for (const pt of filteredPoints) {
    const v =
      metric === "cpu"
        ? pt.cpu_percent
        : metric === "memory"
          ? pt.memory_usage_bytes
          : pt.gpu?.utilization_percent ?? null;
    if (v !== null && v > peak) peak = v;
  }
  const yMax = peak > 0 ? peak * 1.12 : metric === "memory" ? 128 * 1024 * 1024 : 100;

  const width = 520;
  const height = 165;
  const padL = 62;
  const padR = 14;
  const padT = 14;
  const padB = 26;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const xFor = (sec: number) => padL + ((sec - minSec) / Math.max(1, maxSec - minSec)) * plotW;
  const yFor = (val: number) => padT + plotH - (Math.min(yMax, Math.max(0, val)) / yMax) * plotH;

  return (
    <div className="panel panel-padded">
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: "8px",
        }}
      >
        <div style={{ fontWeight: 600, fontSize: "var(--text-sm)" }}>{title}</div>
        <div style={{ display: "flex", gap: "10px", fontSize: "var(--text-xs)" }}>
          {grouped.map((g) => (
            <span key={g.key} style={{ display: "inline-flex", alignItems: "center", gap: "5px" }}>
              <span
                style={{
                  width: "8px",
                  height: "3px",
                  borderRadius: "2px",
                  background: componentColor(g.component),
                  display: "inline-block",
                }}
              />
              {g.component}
            </span>
          ))}
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: "100%", height: "auto", display: "block" }}>
        {[0, 0.5, 1].map((frac) => {
          const val = yMax * frac;
          const y = yFor(val);
          return (
            <g key={frac}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="#ece8df" />
              <text
                x={padL - 8}
                y={y + 4}
                textAnchor="end"
                fill="#647082"
                fontSize="10"
                fontFamily="var(--font-mono)"
              >
                {metric === "memory" ? formatBytes(val) : `${val.toFixed(0)}%`}
              </text>
            </g>
          );
        })}

        {[minSec, Math.round((minSec + maxSec) / 2), maxSec].map((sec, idx) => (
          <text
            key={`${sec}-${idx}`}
            x={xFor(sec)}
            y={height - 6}
            textAnchor="middle"
            fill="#647082"
            fontSize="10"
            fontFamily="var(--font-mono)"
          >
            {sec}s
          </text>
        ))}

        {grouped.map((g) => {
          const color = componentColor(g.component);
          const pts = g.points.map((pt) => {
            const val =
              metric === "cpu"
                ? pt.cpu_percent
                : metric === "memory"
                  ? pt.memory_usage_bytes
                  : pt.gpu?.utilization_percent ?? null;
            return { x: xFor(pt.second), y: val === null ? null : yFor(val) };
          });
          const d = buildSegmentedPath(pts);
          return d ? (
            <path
              key={g.key}
              d={d}
              fill="none"
              stroke={color}
              strokeWidth={2}
              strokeLinejoin="round"
            />
          ) : null;
        })}
      </svg>
    </div>
  );
}

