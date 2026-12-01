"""Profile discovery and cost/execution explanation helpers."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from dotenv import dotenv_values

from app.config import Settings
from app.db.settings_repo import SettingsRepository
from app.models.schemas import ProfileDescriptor


def lookup_env_or_dotenv(aries_root: Path, key_name: str | None) -> str | None:
    """Check process env then .env files without mutating global os.environ or logging values."""
    if not key_name:
        return None
    val = os.environ.get(key_name)
    if val and val.strip():
        return val.strip()
    for env_path in (aries_root / ".env", aries_root / "tools" / "dashboard" / ".env"):
        if env_path.is_file():
            values = dotenv_values(env_path)
            candidate = values.get(key_name)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    return None


def _is_local_url(url: str | None) -> bool:
    if not url:
        return False
    lower = url.lower()
    return any(host in lower for host in ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal"))


def _charge_warning(runtime_backend: str | None, runtime_mode: str | None, model_base_url: str | None) -> tuple[bool, str]:
    backend = (runtime_backend or "").lower()
    mode = (runtime_mode or "").lower()
    if mode == "managed" or _is_local_url(model_base_url):
        return False, "Targets a local or ARIES-managed model runtime (no external API charges expected)."
    if backend == "deepseek":
        return True, "Uses external DeepSeek API; running this profile may incur API token charges."
    if backend == "openai":
        return True, f"Uses external OpenAI-compatible endpoint ({model_base_url or 'remote'}); model calls may incur API charges."
    if backend == "sglang":
        return False, "Uses external SGLang server; verify hosting costs on the remote endpoint."
    return True, "Uses an external model service; verify whether your API key incurs token charges."


def _describe_profile(data: dict[str, Any]) -> str:
    harness = (data.get("harness") or {}).get("type") or "unknown harness"
    bench = (data.get("benchmark") or {}).get("type") or "unknown benchmark"
    tasks = (data.get("benchmark") or {}).get("tasks") or []
    task_summary = f"{len(tasks)} task(s): {', '.join(str(t) for t in tasks[:3])}" + ("..." if len(tasks) > 3 else "") if tasks else "configured benchmark tasks"
    bridge = (data.get("bridge") or {}).get("type") or "bridge"
    backend = ((data.get("sandbox") or {}).get("deployment") or {}).get("backend") or "docker"
    model = (data.get("model") or {}).get("id") or (data.get("model") or {}).get("model") or "configured model"
    return f"Runs {harness} on {bench} ({task_summary}) using {model} over {bridge} in {backend} sandboxes."


def _load_profile_file(
    path: Path,
    base_dir: Path,
    source: str,
    aries_root: Path,
    settings_repo: SettingsRepository | None = None,
) -> ProfileDescriptor | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(raw, dict):
        return None
    # Skip non-profile JSONs in .cache
    if "benchmark" not in raw or "harness" not in raw:
        return None

    rel = path.relative_to(base_dir).as_posix()
    profile_id = f"{source}:{rel}"
    runtime = raw.get("runtime") or {}
    model = raw.get("model") or {}
    bench = raw.get("benchmark") or {}
    harness = raw.get("harness") or {}
    bridge = raw.get("bridge") or {}
    sandbox_dep = (raw.get("sandbox") or {}).get("deployment") or {}

    runtime_backend = runtime.get("backend")
    runtime_mode = runtime.get("mode")
    model_base_url = model.get("base_url")
    api_key_env = model.get("api_key_env")
    may_charge, charge_note = _charge_warning(runtime_backend, runtime_mode, model_base_url)
    env_key_str = str(api_key_env) if api_key_env else None
    has_env_key = bool(lookup_env_or_dotenv(aries_root, env_key_str))
    has_db_key = bool(settings_repo and settings_repo.has_key_for_env(env_key_str))
    api_key_configured = has_env_key or has_db_key
    api_key_source = "settings_db" if has_db_key else ("env" if has_env_key else None)

    return ProfileDescriptor(
        id=profile_id,
        name=str(raw.get("name") or path.stem),
        relative_path=f"{source}/{rel}" if source == "profiles" else f".cache/{rel}",
        source=source,
        harness_type=harness.get("type"),
        benchmark_type=bench.get("type"),
        tasks=[str(t) for t in (bench.get("tasks") or [])],
        bridge_type=bridge.get("type"),
        deployment_backend=sandbox_dep.get("backend"),
        runtime_backend=runtime_backend,
        runtime_mode=runtime_mode,
        model_id=model.get("id") or model.get("model"),
        model_base_url=model_base_url,
        api_key_env=api_key_env,
        api_key_configured=api_key_configured,
        api_key_source=api_key_source,
        may_incur_charges=may_charge,
        charge_note=charge_note,
        description=_describe_profile(raw),
    )


class ProfileCatalog:
    def __init__(self, settings: Settings, settings_repo: SettingsRepository | None = None) -> None:
        self._settings = settings
        self._settings_repo = settings_repo

    def list_profiles(self) -> list[ProfileDescriptor]:
        items: list[ProfileDescriptor] = []
        if self._settings.cache_dir.is_dir():
            for path in sorted(self._settings.cache_dir.glob("*.json")):
                desc = _load_profile_file(
                    path, self._settings.cache_dir, "cache", self._settings.aries_root, self._settings_repo
                )
                if desc is not None:
                    items.append(desc)
        if self._settings.profiles_dir.is_dir():
            for path in sorted(self._settings.profiles_dir.rglob("*.json")):
                desc = _load_profile_file(
                    path, self._settings.profiles_dir, "profiles", self._settings.aries_root, self._settings_repo
                )
                if desc is not None:
                    items.append(desc)
        return items

    def resolve_profile_path(self, profile_id: str) -> tuple[Path, dict[str, Any]]:
        if ":" not in profile_id:
            raise ValueError("Profile ID must be prefixed with 'profiles:' or 'cache:'")
        source, rel = profile_id.split(":", 1)
        if source == "profiles":
            base = self._settings.profiles_dir
        elif source == "cache":
            base = self._settings.cache_dir
        else:
            raise ValueError(f"Unsupported profile source: {source}")
        candidate = (base / rel).resolve()
        if base.resolve() not in candidate.parents:
            raise ValueError("Profile path escapes allowed directory")
        if not candidate.is_file():
            raise FileNotFoundError(f"Profile not found: {profile_id}")
        raw = json.loads(candidate.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError("Profile JSON must be an object")
        return candidate, raw

