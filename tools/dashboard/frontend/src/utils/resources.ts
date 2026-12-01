import type { ResourcePoint } from "../types/api";

export interface ComponentSeries {
  key: string;
  component: string;
  runtimeId: string;
  runtimeName: string;
  substrate: string | null;
  points: ResourcePoint[];
}

/**
 * Group flat resource points by (component, runtime_id) while preserving chronological order.
 * Never replaces null/baseline values with zero.
 */
export function groupResourceSeries(points: ResourcePoint[]): ComponentSeries[] {
  const map = new Map<string, ComponentSeries>();
  for (const pt of points) {
    const key = `${pt.component}:${pt.runtime_id}`;
    let entry = map.get(key);
    if (!entry) {
      entry = {
        key,
        component: pt.component,
        runtimeId: pt.runtime_id,
        runtimeName: pt.runtime_name,
        substrate: pt.substrate,
        points: [],
      };
      map.set(key, entry);
    }
    if (!entry.substrate && pt.substrate) {
      entry.substrate = pt.substrate;
    }
    entry.points.push(pt);
  }
  return Array.from(map.values()).sort((a, b) => a.component.localeCompare(b.component));
}

/**
 * Build SVG polyline segments broken wherever a value is null/unavailable
 * so baseline gaps are visibly honest instead of falsely dropping to zero.
 */
export function buildSegmentedPath(
  points: Array<{ x: number; y: number | null }>
): string {
  const parts: string[] = [];
  let inSegment = false;
  for (const pt of points) {
    if (pt.y === null || Number.isNaN(pt.y)) {
      inSegment = false;
      continue;
    }
    parts.push(`${inSegment ? "L" : "M"}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`);
    inSegment = true;
  }
  return parts.join(" ");
}

export function timeExtent(points: ResourcePoint[]): { minSec: number; maxSec: number } {
  if (points.length === 0) return { minSec: 0, maxSec: 1 };
  let minSec = points[0].second;
  let maxSec = points[0].second;
  for (const pt of points) {
    if (pt.second < minSec) minSec = pt.second;
    if (pt.second > maxSec) maxSec = pt.second;
  }
  if (maxSec <= minSec) maxSec = minSec + 1;
  return { minSec, maxSec };
}

