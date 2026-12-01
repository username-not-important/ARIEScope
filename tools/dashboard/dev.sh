#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"

docker compose -f "$ROOT/docker-compose.yml" up -d postgres

echo "Waiting for Postgres on 127.0.0.1:5433..."
for _ in $(seq 1 30); do
  if docker exec aries-dashboard-postgres pg_isready -U "${ARIES_PG_USER:-aries}" -d "${ARIES_PG_DB:-aries_dashboard}" >/dev/null 2>&1; then
    break
  fi
  sleep 0.5
done

pids=()
cleanup() {
  for pid in "${pids[@]:-}"; do
    kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT INT TERM

(cd "$ROOT/backend" && .venv/bin/python main.py) &
pids+=("$!")

(cd "$ROOT/frontend" && bun run dev) &
pids+=("$!")

echo "ARIES Research Dashboard running at http://127.0.0.1:5174 (API: http://127.0.0.1:8450)"
wait

