"""Honest resource telemetry parser supporting ARIES monitor schema v5 and v6.

Preserves ARIES's measurement invariants:
- `status: "unsupported"` is never converted to zero.
- Initial per-runtime CPU baseline samples have `cpu_percent = None` and
  `is_cpu_baseline = True` (schema v6 omits `cpu_percent`; schema v5 wrote `0`
  on the first observation per runtime, which is normalized to baseline here).
- GPU rows never fabricate CPU or container memory fields.
- Substrate/collection tags are propagated to both series points and summaries.
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from app.models.schemas import (
    ComponentResourceStats,
    GPUReadingOut,
    ResourcePoint,
    ResourceSeriesResponse,
)
from app.parsers.artifacts import read_json_file, read_jsonl_file


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return int(value)
    return None


def _as_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def parse_gpu_reading(raw: Any) -> GPUReadingOut | None:
    if not isinstance(raw, dict):
        return None
    return GPUReadingOut(
        index=int(raw.get("index", 0)),
        uuid=str(raw.get("uuid") or ""),
        utilization_percent=_as_float(raw.get("utilization_percent")),
        memory_utilization_percent=_as_float(raw.get("memory_utilization_percent")),
        memory_usage_bytes=_as_int(raw.get("memory_usage_bytes")),
        memory_total_bytes=_as_int(raw.get("memory_total_bytes")),
        power_watts=_as_float(raw.get("power_watts")),
        temperature_celsius=_as_float(raw.get("temperature_celsius")),
    )


def parse_resource_row(
    row: dict[str, Any],
    schema_version: int | None,
    seen_runtimes: set[tuple[str, str]],
) -> ResourcePoint:
    component = str(row.get("component") or "unknown")
    runtime_id = str(row.get("runtime_id") or "")
    runtime_name = str(row.get("runtime_name") or runtime_id)
    substrate = row.get("substrate")
    substrate_str = str(substrate) if isinstance(substrate, str) and substrate else None

    gpu = parse_gpu_reading(row.get("gpu"))
    runtime_key = (component, runtime_id)
    first_seen = runtime_key not in seen_runtimes
    seen_runtimes.add(runtime_key)

    if gpu is not None:
        return ResourcePoint(
            sequence=int(row.get("sequence", 0)),
            second=int(row.get("second", 0)),
            time=str(row.get("time") or ""),
            component=component,
            substrate=substrate_str or "nvidia-smi",
            runtime_id=runtime_id,
            runtime_name=runtime_name,
            is_cpu_baseline=False,
            cpu_percent=None,
            cpu_usage_nanoseconds=None,
            memory_usage_bytes=None,
            memory_limit_bytes=None,
            gpu=gpu,
        )

    raw_cpu_pct = _as_float(row.get("cpu_percent"))
    is_baseline = False
    if raw_cpu_pct is None:
        # Schema v6: omitted cpu_percent marks an initial/reset baseline.
        is_baseline = True
    elif schema_version is not None and schema_version < 6 and first_seen and raw_cpu_pct == 0.0:
        # Schema v5 backward compatibility: first reading for a runtime was a baseline zero.
        raw_cpu_pct = None
        is_baseline = True

    return ResourcePoint(
        sequence=int(row.get("sequence", 0)),
        second=int(row.get("second", 0)),
        time=str(row.get("time") or ""),
        component=component,
        substrate=substrate_str,
        runtime_id=runtime_id,
        runtime_name=runtime_name,
        is_cpu_baseline=is_baseline,
        cpu_percent=raw_cpu_pct,
        cpu_usage_nanoseconds=_as_int(row.get("cpu_usage_nanoseconds")),
        memory_usage_bytes=_as_int(row.get("memory_usage_bytes")),
        memory_limit_bytes=_as_int(row.get("memory_limit_bytes")),
        gpu=None,
    )


def summarize_points(
    points: list[ResourcePoint],
    index_components: list[dict[str, Any]] | None = None,
) -> list[ComponentResourceStats]:
    grouped: dict[tuple[str, str], list[ResourcePoint]] = defaultdict(list)
    for point in points:
        grouped[(point.component, point.runtime_id)].append(point)

    index_meta: dict[tuple[str, str], dict[str, Any]] = {}
    for entry in index_components or []:
        if isinstance(entry, dict):
            key = (str(entry.get("component") or ""), str(entry.get("runtime_id") or ""))
            index_meta[key] = entry

    all_keys = sorted(set(grouped.keys()) | set(index_meta.keys()))
    summaries: list[ComponentResourceStats] = []
    for key in all_keys:
        pts = grouped.get(key, [])
        meta = index_meta.get(key, {})
        component, runtime_id = key
        runtime_name = (
            (pts[0].runtime_name if pts else None)
            or str(meta.get("runtime_name") or runtime_id)
        )
        substrate = (
            next((p.substrate for p in pts if p.substrate), None)
            or (str(meta.get("substrate")) if meta.get("substrate") else None)
        )
        cpu_vals = [p.cpu_percent for p in pts if p.cpu_percent is not None]
        mem_vals = [p.memory_usage_bytes for p in pts if p.memory_usage_bytes is not None]
        limit_vals = [
            p.memory_limit_bytes
            for p in pts
            if p.memory_limit_bytes is not None and p.memory_limit_bytes > 0
        ]
        gpu_util_vals = [
            p.gpu.utilization_percent
            for p in pts
            if p.gpu is not None and p.gpu.utilization_percent is not None
        ]
        gpu_mem_vals = [
            p.gpu.memory_usage_bytes
            for p in pts
            if p.gpu is not None and p.gpu.memory_usage_bytes is not None
        ]
        seconds = [p.second for p in pts]
        summaries.append(
            ComponentResourceStats(
                component=component,
                substrate=substrate,
                runtime_id=runtime_id,
                runtime_name=runtime_name,
                sample_count=len(pts) if pts else int(meta.get("sample_count") or 0),
                first_second=min(seconds) if seconds else _as_int(meta.get("first_second")),
                last_second=max(seconds) if seconds else _as_int(meta.get("last_second")),
                peak_cpu_percent=max(cpu_vals) if cpu_vals else None,
                avg_cpu_percent=(sum(cpu_vals) / len(cpu_vals)) if cpu_vals else None,
                peak_memory_bytes=max(mem_vals) if mem_vals else None,
                memory_limit_bytes=max(limit_vals) if limit_vals else None,
                peak_gpu_utilization_percent=max(gpu_util_vals) if gpu_util_vals else None,
                peak_gpu_memory_bytes=max(gpu_mem_vals) if gpu_mem_vals else None,
            )
        )
    return summaries


def load_monitor_series(monitor_dir: Path, default_scope: str = "task") -> ResourceSeriesResponse:
    index_data = read_json_file(monitor_dir / "index.json")
    index_dict = index_data if isinstance(index_data, dict) else {}
    resources_path = monitor_dir / str(index_dict.get("resources_file") or "resources.jsonl")

    if not index_dict and not resources_path.is_file():
        return ResourceSeriesResponse(
            scope=default_scope,
            status="not_enabled",
            reason="No resource monitor artifacts recorded for this scope.",
        )

    schema_version = _as_int(index_dict.get("schema_version"))
    scope = str(index_dict.get("scope") or default_scope)
    status = str(index_dict.get("status") or ("running" if resources_path.is_file() else "not_enabled"))
    reason = index_dict.get("reason")
    error = index_dict.get("error")
    interval_ms = _as_int(index_dict.get("interval_milliseconds"))

    if status == "unsupported":
        return ResourceSeriesResponse(
            scope=scope,
            status="unsupported",
            reason=str(reason) if reason else "Resource monitoring unsupported on this substrate.",
            error=str(error) if error else None,
            schema_version=schema_version,
            interval_ms=interval_ms,
            substrates=[],
            components=[],
            points=[],
        )

    raw_rows = read_jsonl_file(resources_path)
    seen_runtimes: set[tuple[str, str]] = set()
    points = [parse_resource_row(row, schema_version, seen_runtimes) for row in raw_rows]
    index_components = index_dict.get("components")
    components = summarize_points(
        points,
        index_components if isinstance(index_components, list) else None,
    )
    substrates = sorted({c.substrate for c in components if c.substrate})

    return ResourceSeriesResponse(
        scope=scope,
        status=status,
        reason=str(reason) if reason else None,
        error=str(error) if error else None,
        schema_version=schema_version,
        interval_ms=interval_ms,
        substrates=substrates,
        components=components,
        points=points,
    )

