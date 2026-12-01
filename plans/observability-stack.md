# ARIES Research Observability Stack Plan (Top-Down)

This plan defines a **lightweight, highly observable local research stack** for
ARIES. It intentionally avoids heavy production-platform infrastructure (no
multi-tenant RBAC, no distributed object stores, no ClickHouse/Prometheus
clusters) so researchers can iterate quickly while preserving ARIES's core
guarantees: exact reproducibility, honest measurement semantics, verifier
isolation, and credential confidentiality.

It is also designed for **zero-waste alignment with ARTA**: the observability
protocol (OTLP -> Arize Phoenix), index database (Postgres), and dashboard
sidecar (Python/FastAPI + React) match ARTA's existing stack so ideas and
components can be reused cleanly later.

## 1. Architecture Overview (Top-Down)

```mermaid
flowchart TB
    subgraph UI["Local Research UIs"]
        Dash["ARIES Research Dashboard (React: Live Runs, Resource Charts, Sweeps, Comparisons)"]
        PhoenixUI["Arize Phoenix UI (Optional: Deep OTLP Trace & LLM Span Inspection)"]
    end

    subgraph Sidecar["Standalone Research Sidecar (Python / FastAPI)"]
        API["FastAPI Server (SSE Live Tailer, Run/Sweep Launcher, Comparison API)"]
        Sweep["Matrix / Parameter-Sweep Runner (Grid Execution & Resume)"]
        Indexer["Postgres Run & Sweep Indexer (Rebuildable from runs/)"]
    end

    subgraph Storage["Lightweight Local Storage"]
        PG["Postgres (Run/Sweep Index + Optional Phoenix Store)"]
        Runs["Local runs/ Directory (Canonical Source of Truth)"]
        Phoenix["Arize Phoenix (Local OTLP Collector & Trace Store)"]
    end

    subgraph Core["ARIES Go Core (Minimal Targeted Hooks)"]
        Runner["Runner (Lifecycle, Isolation Gates, Opt-in OTLP Root Spans)"]
        Harness["AgentHarness (OpenClaw, Hermes, Codex)"]
        Model["Model Runtime (SGLang, vLLM, DeepSeek, OpenAI-compat)"]
        Bridge["ToolBridge (gRPC / SSH Audit + Opt-in OTLP Tool Spans)"]
        Monitor["ToolSandbox & Monitor (Resource Schema v6)"]
    end

    Dash <-->|HTTP + SSE| API
    Dash -.->|Deep Links by trace_id| PhoenixUI
    API --> Sweep
    API --> Indexer
    API -->|Tail JSONL| Runs
    Sweep -->|Subprocess bin/aries| Runner
    Indexer -->|Read Artifacts| Runs
    Indexer <--> PG

    Runner --> Harness
    Harness --> Model
    Harness --> Bridge
    Bridge --> Monitor

    Runner -.->|Append-Only Artifacts| Runs
    Bridge -.->|tool-calls.jsonl| Runs
    Monitor -.->|resources.jsonl v6 + index.json| Runs

    Runner -.->|Opt-in OTLP| Phoenix
    Harness -.->|Opt-in OTLP| Phoenix
    Bridge -.->|Opt-in OTLP| Phoenix
    Phoenix <--> PG
    PhoenixUI <--> Phoenix
```

## 2. Responsibility Split

- **Local `runs/` directory (Canonical Source of Truth):** Every run remains
  self-contained and reproducible on disk (`run-result.json`,
  `live-validation.json`, `aries.log`, `bridge/tool-calls.jsonl`,
  `monitor/resources.jsonl`, harness telemetry, and evaluation outputs).
- **ARIES Research Dashboard (Python/FastAPI + React sidecar):** Owns live run
  launching, **realtime visualizations** (lifecycle timeline, live CPU/mem/GPU
  charts, tool-call stream), benchmark & verifier summaries, **matrix/parameter
  sweeps**, and side-by-side run comparisons.
- **Arize Phoenix (Optional local container):** Owns deep LLM prompt, response,
  and nested span inspection via OTLP. Runs remain fully functional without
  Phoenix; when enabled, the dashboard deep-links directly into Phoenix traces
  by `trace_id` / `run_id`.
- **Postgres Index:** ARIES currently has neither SQLite nor Postgres. A single
  lightweight local Postgres instance indexes run metadata, sweep grids,
  outcomes, and summary stats from `runs/` for instant filtering and
  comparisons. Because `runs/` is canonical, the Postgres index can be dropped
  and rebuilt at any time.

## 3. Targeted ARIES Go Core Hooks

Keep Go core changes minimal and upstream-friendly:

1. **Resource Schema v6 (`pkg/monitor`):**
   - Make initial CPU baseline and unavailable fields **nullable** (never
     fabricated `0`), preserving ARIES's invariant that `unsupported != 0`.
   - Separate GPU device observations (`GPUResourceReading`) from container
     CPU/memory rows instead of serializing zero CPU/memory fields on GPU rows.
   - Tag every series and `monitor/index.json` with its substrate and
     collection method (`docker-cgroup`, `k8s-prometheus`, `apptainer-proc-pss`,
     `nvidia-smi`) so cross-substrate comparisons remain honest.
2. **Opt-in OTLP Exporter (leveraging `go.opentelemetry.io/otel`):**
   - Controlled by a single optional endpoint setting (e.g.,
     `OTEL_EXPORTER_OTLP_ENDPOINT` / `PHOENIX_COLLECTOR_ENDPOINT`); strict
     no-op when unset.
   - Propagates W3C TraceContext (`traceparent`) and lightweight correlation
     attributes (`run_id`, `task_id`, `sandbox_id`, `tool_call_id`, `sweep_id`)
     from `Runner` to `ToolBridge` and compatible harnesses, with timestamp and
     sequence fallback for unmodified harnesses and SSH dialects.
   - Never exports credentials, verifier material, or raw wire logs
     (`ssh_raw.log` / `grpc_raw.log`).

## 4. Extended Experimentation Tooling

- **Matrix / Parameter-Sweep Runner:**
  - Define experiment grids in a lightweight YAML/JSON spec (e.g., varying
    `model × harness × context_length × sandbox_limits` across a fixed task
    set).
  - Generates explicit per-cell ARIES profiles, executes them via `bin/aries`,
    tags each run with a `sweep_id` and cell parameters in Postgres, and
    supports **resuming** interrupted or partially failed sweeps without
    re-running completed cells.
  - Feeds directly into the dashboard's side-by-side comparison views.

## 5. Phased Implementation

1. **Phase 1 — Honest Metrics & Live Local Dashboard**
   - Upgrade `pkg/monitor` to **schema v6** (nullable baselines, separated GPU
     rows, substrate tags).
   - Stand up the Python/FastAPI + React **ARIES Research Dashboard** with
     Postgres indexing over `runs/`, live SSE tailing, realtime CPU/mem/GPU
     charts, and benchmark/verifier inspection ([plans/dashboard.md](dashboard.md)).
2. **Phase 2 — Opt-in Arize Phoenix Integration**
   - Add the opt-in OTLP exporter to ARIES `Runner` and `ToolBridge` targeting
     local Arize Phoenix.
   - Add deep links between the ARIES Dashboard timeline and Phoenix trace
     views.
3. **Phase 3 — Matrix / Parameter-Sweep Runner & Comparisons**
   - Implement the sweep spec runner (launch, pause, resume, retry failed
     cells) backed by Postgres sweep tables.
   - Add sweep-level comparison tables and side-by-side trajectory/resource
     diffs in the dashboard.
