# ARIES Research Dashboard Plan

Build a lightweight local research dashboard (standalone **Python/FastAPI +
React** sidecar, aligned with ARTA's stack for future reuse) that makes ARIES
experiments easy to launch, observe in realtime, sweep across configurations,
and compare. Use existing `runs/` artifacts as the canonical source of evidence,
indexed in a rebuildable local **Postgres** database, with optional deep links
to **Arize Phoenix** for detailed OTLP LLM/span inspection.

See [plans/observability-stack.md](observability-stack.md) for the full
top-down observability architecture.

## First version

- **Run browser & Postgres index:** Index `runs/` into a rebuildable local
  Postgres database to list and filter previous runs by profile, harness,
  benchmark, model, status, duration, and outcomes.
- **Single-run & matrix/sweep launcher:**
  - Start a single experiment by choosing a profile, harness, benchmark, model,
    and task, showing what will run and when model use may incur charges.
  - Define and launch **matrix/parameter sweeps** (e.g., `model × harness ×
    context_length × sandbox_limits`), track progress per cell, and resume
    interrupted or failed cells without re-running completed ones.
  - Run locally by spawning `bin/aries`; accept credentials privately via
    environment variables or `0600` key files and keep them out of profiles,
    Postgres, and logs.
- **Realtime timeline & resource charts:**
  - Show live progress as a readable timeline: model connection, sandbox start,
    agent execution, tool calls, evaluation, and cleanup, with expandable
    technical details.
  - Render live CPU, memory, and GPU charts from `monitor/resources.jsonl`
    (honoring `status: "unsupported"` and schema v6 nullable baselines so
    missing data is never plotted as zero).
- **Clear outcome summaries & evidence links:**
  - Summarize results in plain language, clearly separating harness completion,
    isolation-gate confirmation, benchmark evaluation, and cleanup outcomes.
  - Show the agent's final response, verifier checks, and ordered tool activity
    with filters (commands, errors, model calls, benchmark checks), plus links
    to raw local artifacts and optional Arize Phoenix traces (`trace_id`).
- **Side-by-side comparison:** Compare runs or sweep cells side by side by
  pass/fail outcome, duration, model, harness, tool counts, and resource
  measurements (tagging substrate/collection method and marking unavailable
  measurements honestly).

## Realtime inspection (technical details)

Because ARIES writes structured, append-only artifacts as a run progresses, the
FastAPI dashboard backend provides realtime inspection without modifying
ARIES's core execution loop:

- **Ingestion sources (tailing on disk):**
  - `runs/<run-id>/aries.log`: JSON-formatted Logrus entries (`RFC3339Nano`
    timestamps) covering profile preparation, model runtime lifecycle, task
    admission, and `task finished` outcomes.
  - `runs/<run-id>/<task-id>/bridge/tool-calls.jsonl`: Line-delimited JSON
    records stamped in sequence as each sandbox tool call completes or is
    refused (`started_at`, `timestamp`, `duration_ms`, `operation_class`,
    `command`/`argv`, `exit_code`, byte counts, and `tool_call_id` on gRPC).
  - `runs/<run-id>/<task-id>/monitor/resources.jsonl` and
    `runs/<run-id>/infrastructure/bridge/monitor/resources.jsonl`: Per-second
    (Docker/Apptainer) or scrape-interval (Kubernetes) CPU, memory, and NVIDIA
    GPU samples (schema v5 with v6 nullable-baseline/substrate-tag support).
  - Harness-specific live files where available (e.g. Hermes
    `telemetry/sessions.jsonl` and `telemetry/otel-spans.jsonl`; OpenClaw
    `harness/gateway.log`).
- **Backend-to-UI transport:**
  - Expose an HTTP Server-Sent Events (SSE) stream per active run or sweep
    (e.g. `/api/runs/:id/stream`) driven by a file-watcher/tailer with
    incremental byte-offset reads that parses complete newline-delimited JSON
    records and pushes normalized timeline and metric events to React.
  - Support cursor/offset resumption so reconnecting clients or page reloads
    catch up cleanly from disk without losing earlier events.
- **Timeline normalization & correlation:**
  - Merge events from `aries.log`, `bridge/tool-calls.jsonl`, and harness
    telemetry into a single chronological stream keyed by `run_id`, `task_id`,
    and `RFC3339Nano` timestamp.
  - Link model/harness tool calls to sandbox executions via `tool_call_id` when
    present (`hermes-grpc`), and fall back to timestamp/sequence ordering on SSH
    bridges.
  - When opt-in OTLP export to Arize Phoenix is enabled, surface direct links
    from timeline spans/tasks to the corresponding Phoenix trace.
- **Isolation & privacy boundaries:**
  - Never expose verifier files or raw `bridge/*_raw.log` payloads in the live
    stream by default; gate raw payload expansion behind explicit user action
    and keep credentials out of all streamed payloads and Postgres tables.
  - Keep the tailer and Postgres indexer strictly read-only on `runs/` so
    dashboard failures or restarts cannot interfere with an in-flight ARIES run
    or its cleanup gates.

Preserve ARIES's existing task lifecycle, verifier isolation, credential
handling, and distinction between harness, evaluation, and cleanup outcomes.
