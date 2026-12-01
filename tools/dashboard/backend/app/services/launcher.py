"""Subprocess launcher for bin/aries with private credential handling."""

from __future__ import annotations

import contextlib
import copy
import json
import logging
import os
import re
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.config import Settings
from app.db.settings_repo import SettingsRepository
from app.models.schemas import ActiveJobStatus, LaunchRunRequest, LaunchRunResponse
from app.parsers.artifacts import redact_secrets
from app.services.indexer import RunIndexer
from app.services.profiles import ProfileCatalog, _charge_warning, lookup_env_or_dotenv

logger = logging.getLogger(__name__)

_RUN_ID_PATTERNS = (
    re.compile(r'"run_id"\s*:\s*"([^"]+)"'),
    re.compile(r'run_id=([^\s"]+)', re.IGNORECASE),
)

_HARNESS_DEFAULT_BRIDGE = {
    "openclaw": "openclaw-ssh",
    "hermes": "hermes-ssh",
    "codex": "codex-ssh",
}


def _utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def build_effective_profile(
    base_profile: dict[str, Any],
    base_path: Path,
    request: LaunchRunRequest,
) -> tuple[dict[str, Any], bool]:
    """Return an updated profile dict without any secret values and whether overrides were applied."""
    profile = copy.deepcopy(base_profile)
    modified = False

    # Resolve relative versions_file / overrides_file against the original profile directory so a
    # temp profile file in another directory still finds configs/versions.json accurately.
    for key in ("versions_file", "overrides_file"):
        val = profile.get(key)
        if isinstance(val, str) and val.strip():
            resolved = (base_path.parent / val).resolve()
            profile[key] = str(resolved)

    if request.run_name and request.run_name.strip():
        profile["name"] = request.run_name.strip()
        modified = True

    if request.harness_type and request.harness_type.strip():
        h_type = request.harness_type.strip()
        profile.setdefault("harness", {})["type"] = h_type
        bridge = profile.setdefault("bridge", {})
        cur_bridge = str(bridge.get("type") or "")
        if not cur_bridge.startswith(h_type):
            bridge["type"] = _HARNESS_DEFAULT_BRIDGE.get(h_type, cur_bridge)
        modified = True

    if request.benchmark_type and request.benchmark_type.strip():
        profile.setdefault("benchmark", {})["type"] = request.benchmark_type.strip()
        modified = True

    if request.tasks is not None and len(request.tasks) > 0:
        profile.setdefault("benchmark", {})["tasks"] = [t.strip() for t in request.tasks if t.strip()]
        modified = True

    if request.model_id and request.model_id.strip():
        profile.setdefault("model", {})["id"] = request.model_id.strip()
        modified = True

    if request.model_base_url and request.model_base_url.strip():
        profile.setdefault("model", {})["base_url"] = request.model_base_url.strip()
        modified = True

    if request.api_key_env and request.api_key_env.strip():
        profile.setdefault("model", {})["api_key_env"] = request.api_key_env.strip()
        modified = True

    if request.concurrency is not None:
        profile.setdefault("execution", {})["concurrency"] = request.concurrency
        modified = True

    return profile, modified


@dataclass
class ManagedJob:
    job_id: str
    profile_name: str
    status: str
    started_at: str
    process: subprocess.Popen[str]
    temp_profile_path: Path | None = None
    run_id: str | None = None
    finished_at: str | None = None
    exit_code: int | None = None
    error: str | None = None
    output_tail: list[str] = field(default_factory=list)


class RunLauncher:
    """Spawns bin/aries safely, keeping credentials solely in child environment variables."""

    def __init__(
        self,
        settings: Settings,
        catalog: ProfileCatalog,
        indexer: RunIndexer,
        settings_repo: SettingsRepository | None = None,
    ) -> None:
        self._settings = settings
        self._catalog = catalog
        self._indexer = indexer
        self._settings_repo = settings_repo
        self._lock = threading.Lock()
        self._jobs: dict[str, ManagedJob] = {}

    def active_run_ids(self) -> set[str]:
        with self._lock:
            return {
                job.run_id
                for job in self._jobs.values()
                if job.run_id and job.status in {"starting", "running"}
            }

    def list_jobs(self) -> list[ActiveJobStatus]:
        with self._lock:
            jobs = list(self._jobs.values())
        return [self._to_status(j) for j in sorted(jobs, key=lambda x: x.started_at, reverse=True)]

    def get_job(self, job_id: str) -> ActiveJobStatus | None:
        with self._lock:
            job = self._jobs.get(job_id)
        return self._to_status(job) if job else None

    def launch(self, request: LaunchRunRequest) -> LaunchRunResponse:
        aries_bin = self._settings.bin_dir / "aries"
        if not aries_bin.is_file():
            raise FileNotFoundError(f"ARIES binary not found at {aries_bin}; run `make build` first.")

        base_path, base_profile = self._catalog.resolve_profile_path(request.profile_id)
        resolved_setting = None
        if self._settings_repo is not None:
            if request.llm_setting_id:
                resolved_setting = self._settings_repo.resolve_for_launch(setting_id=request.llm_setting_id)
                if resolved_setting is None:
                    raise ValueError(f"Saved LLM setting not found: {request.llm_setting_id}")
            else:
                base_model = base_profile.get("model") or {}
                eff_env = (request.api_key_env or base_model.get("api_key_env") or "").strip() or None
                eff_url = (request.model_base_url or base_model.get("base_url") or "").strip() or None
                resolved_setting = self._settings_repo.resolve_for_launch(
                    api_key_env=eff_env,
                    base_url=eff_url,
                )

        effective_req = request
        if request.llm_setting_id and resolved_setting is not None:
            effective_req = request.model_copy(
                update={
                    "model_base_url": request.model_base_url or resolved_setting.base_url,
                    "api_key_env": request.api_key_env or resolved_setting.api_key_env,
                    "model_id": request.model_id or resolved_setting.default_model,
                }
            )

        effective, modified = build_effective_profile(base_profile, base_path, effective_req)

        profile_path = base_path
        temp_profile_path: Path | None = None
        if modified:
            tmp_dir = self._settings.cache_dir / "dashboard-profiles"
            tmp_dir.mkdir(parents=True, exist_ok=True)
            fd, raw_path = tempfile.mkstemp(prefix="aries-run-", suffix=".json", dir=str(tmp_dir))
            os.chmod(raw_path, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(effective, handle, indent=2)
                handle.write("\n")
            profile_path = Path(raw_path)
            temp_profile_path = profile_path

        child_env = os.environ.copy()
        api_key_env = str((effective.get("model") or {}).get("api_key_env") or "").strip()
        runtime = effective.get("runtime") or {}
        model = effective.get("model") or {}
        may_charge, charge_note = _charge_warning(
            runtime.get("backend"), runtime.get("mode"), model.get("base_url")
        )

        if request.api_key_value:
            if not api_key_env:
                raise ValueError("Cannot inject API key: profile has no model.api_key_env configured.")
            child_env[api_key_env] = request.api_key_value
        elif api_key_env:
            resolved_key = (
                resolved_setting.api_key
                if resolved_setting and resolved_setting.api_key
                else lookup_env_or_dotenv(self._settings.aries_root, api_key_env)
            )
            if resolved_key:
                child_env[api_key_env] = resolved_key
            elif may_charge:
                raise ValueError(
                    f"Missing credential: {api_key_env} is not configured in Settings, .env, or backend environment. "
                    f"Add it in Settings or paste it in the API Key Override field."
                )

        existing_runs = (
            {p.name for p in self._settings.runs_dir.iterdir() if p.is_dir()}
            if self._settings.runs_dir.is_dir()
            else set()
        )

        proc = subprocess.Popen(
            [str(aries_bin), str(profile_path)],
            cwd=str(self._settings.aries_root),
            env=child_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            start_new_session=True,
        )

        job_id = f"job-{uuid.uuid4().hex[:10]}"
        profile_name = str(effective.get("name") or base_path.stem)
        job = ManagedJob(
            job_id=job_id,
            profile_name=profile_name,
            status="starting",
            started_at=_utc_now_iso(),
            process=proc,
            temp_profile_path=temp_profile_path,
        )
        with self._lock:
            self._jobs[job_id] = job

        worker = threading.Thread(
            target=self._watch_job,
            args=(job, existing_runs),
            daemon=True,
            name=f"aries-job-{job_id}",
        )
        worker.start()

        # Wait briefly for ARIES to emit run_id so the UI can navigate straight to the run page.
        deadline = time.monotonic() + 1.5
        while time.monotonic() < deadline:
            with self._lock:
                if job.run_id or job.finished_at is not None:
                    break
            time.sleep(0.05)

        return LaunchRunResponse(
            job_id=job_id,
            run_id=job.run_id,
            status=job.status,
            profile_name=profile_name,
            command_preview=f"./bin/aries {profile_path.name}",
            may_incur_charges=may_charge,
            charge_note=charge_note,
        )

    def stop(self, job_or_run_id: str) -> ActiveJobStatus:
        with self._lock:
            target = self._jobs.get(job_or_run_id)
            if target is None:
                target = next((j for j in self._jobs.values() if j.run_id == job_or_run_id), None)
        if target is None:
            raise KeyError(f"No active job found for {job_or_run_id}")

        if target.process.poll() is None:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(target.process.pid, signal.SIGTERM)
            with self._lock:
                target.status = "stopped"
        return self._to_status(target)

    def _watch_job(self, job: ManagedJob, existing_runs: set[str]) -> None:
        try:
            assert job.process.stdout is not None
            for raw_line in job.process.stdout:
                clean_line = redact_secrets(raw_line.rstrip("\n"))
                with self._lock:
                    job.output_tail.append(clean_line)
                    if len(job.output_tail) > 120:
                        job.output_tail = job.output_tail[-120:]
                    if job.status == "starting":
                        job.status = "running"
                    if not job.run_id:
                        detected = self._detect_run_id(clean_line, existing_runs, job.profile_name)
                        if detected:
                            job.run_id = detected
                if job.run_id:
                    self._safe_index(job.run_id)

            exit_code = job.process.wait()
            with self._lock:
                job.exit_code = exit_code
                job.finished_at = _utc_now_iso()
                if not job.run_id:
                    job.run_id = self._detect_run_id("", existing_runs, job.profile_name)
                if job.status != "stopped":
                    job.status = "completed" if exit_code == 0 else "failed"
                    if exit_code != 0 and not job.error:
                        job.error = f"aries exited with code {exit_code}"
        except Exception as exc:  # noqa: BLE001
            with self._lock:
                job.status = "failed"
                job.error = str(exc)
                job.finished_at = _utc_now_iso()
        finally:
            if job.temp_profile_path and job.temp_profile_path.exists():
                with contextlib.suppress(OSError):
                    job.temp_profile_path.unlink()
            if job.run_id:
                self._safe_index(job.run_id)
            else:
                try:
                    self._indexer.reindex_all(active_run_ids=self.active_run_ids())
                except Exception:  # noqa: BLE001
                    logger.exception("Failed to reindex runs after job %s completion", job.job_id)

    def _detect_run_id(self, line: str, existing_runs: set[str], profile_name: str) -> str | None:
        for pattern in _RUN_ID_PATTERNS:
            match = pattern.search(line)
            if match:
                return match.group(1)
        if self._settings.runs_dir.is_dir():
            candidates = [
                p.name
                for p in self._settings.runs_dir.iterdir()
                if p.is_dir() and p.name not in existing_runs and profile_name in p.name
            ]
            if candidates:
                candidates.sort(reverse=True)
                return candidates[0]
        return None

    def _safe_index(self, run_id: str) -> None:
        try:
            self._indexer.index_single_run(run_id, active_run_ids=self.active_run_ids())
        except Exception:  # noqa: BLE001
            logger.exception("Failed to index run %s", run_id)

    @staticmethod
    def _to_status(job: ManagedJob) -> ActiveJobStatus:
        return ActiveJobStatus(
            job_id=job.job_id,
            run_id=job.run_id,
            profile_name=job.profile_name,
            status=job.status,
            started_at=job.started_at,
            finished_at=job.finished_at,
            exit_code=job.exit_code,
            output_tail=list(job.output_tail[-40:]),
            error=job.error,
        )
