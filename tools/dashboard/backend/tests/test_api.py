"""End-to-end API tests against real Postgres and existing ARIES runs/ fixtures."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_api_indexes_and_serves_runs_profiles_and_comparison() -> None:
    settings = Settings.from_env()
    app = create_app(settings)
    with TestClient(app) as client:
        health = client.get("/api/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        reindex = client.post("/api/runs/reindex")
        assert reindex.status_code == 200
        assert reindex.json()["indexed_runs"] >= 1

        runs = client.get("/api/runs")
        assert runs.status_code == 200
        run_list = runs.json()
        assert len(run_list) >= 1

        # Inspect a run with tasks if available
        target = next((r for r in run_list if r["task_count"] > 0), run_list[0])
        run_id = target["run_id"]

        detail = client.get(f"/api/runs/{run_id}")
        assert detail.status_code == 200
        detail_json = detail.json()
        assert detail_json["summary"]["run_id"] == run_id

        timeline = client.get(f"/api/runs/{run_id}/timeline")
        assert timeline.status_code == 200
        assert isinstance(timeline.json(), list)

        resources = client.get(f"/api/runs/{run_id}/resources")
        assert resources.status_code == 200
        res_json = resources.json()
        if res_json["points"]:
            # Honest baseline check: first sandbox/harness point should not fabricate cpu_percent
            first_container = next((p for p in res_json["points"] if p["gpu"] is None), None)
            if first_container:
                assert first_container["is_cpu_baseline"] is True
                assert first_container["cpu_percent"] is None

        if detail_json["tasks"]:
            tid = detail_json["tasks"][0]["task_id"]
            ev = client.get(f"/api/runs/{run_id}/tasks/{tid}/evaluation")
            assert ev.status_code == 200

        # SSE stream smoke test
        with client.stream("GET", f"/api/runs/{run_id}/stream") as stream_resp:
            assert stream_resp.status_code == 200
            chunks = list(stream_resp.iter_text())
            joined = "".join(chunks)
            assert "event: complete" in joined

        # Profiles discovery
        profiles = client.get("/api/profiles")
        assert profiles.status_code == 200
        assert len(profiles.json()) >= 1

        # Comparison endpoint
        if len(run_list) >= 2:
            cmp_resp = client.get(
                "/api/runs/compare",
                params=[("run_ids", run_list[0]["run_id"]), ("run_ids", run_list[1]["run_id"])],
            )
            assert cmp_resp.status_code == 200
            assert len(cmp_resp.json()["runs"]) == 2

