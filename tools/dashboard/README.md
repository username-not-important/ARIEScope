# ARIES Research Dashboard

Lightweight local research workbench for launching, streaming, and comparing
ARIES experiments while keeping `runs/` as the canonical source of truth.

## Architecture

- **Backend (`backend/`)**: FastAPI sidecar (`127.0.0.1:8450`) that indexes
  `runs/` into a rebuildable local Postgres database, launches `bin/aries`
  subprocesses with private environment-only credential injection, and exposes
  an incremental byte-offset SSE stream (`/api/runs/{run_id}/stream`) with
  `Last-Event-ID` cursor resumption.
- **Frontend (`frontend/`)**: React + TypeScript + Vite UI (`127.0.0.1:5174`)
  with a synchronized trajectory/resource swimlane scrubber, 4-gate ARIES
  integrity strip, honest schema v5/v6 telemetry charts, gated raw bridge log
  inspection, and side-by-side run comparison.
- **Storage (`docker-compose.yml`)**: Dedicated local Postgres 16 container on
  port `5433` (and an optional `--profile phoenix` Arize Phoenix container).

## Quick Start

```sh
# From repository root:
./tools/dashboard/dev.sh
```

Or run components individually:

```sh
docker compose -f tools/dashboard/docker-compose.yml up -d postgres

cd tools/dashboard/backend
uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/python main.py

cd ../frontend
bun install && bun run dev
```

Open `http://127.0.0.1:5174`.

