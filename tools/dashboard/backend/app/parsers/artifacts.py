"""Safe filesystem utilities and core JSON/JSONL artifact loaders for ARIES runs."""

from __future__ import annotations

import contextlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any

from app.models.schemas import ArtifactRef, EvaluationDetail, VerifierCheck

SENSITIVE_FILENAMES = frozenset({"ssh_raw.log", "grpc_raw.log"})
VERIFIER_DIR_NAMES = frozenset({"verifier", "tests"})
MAX_PREVIEW_BYTES = 64 * 1024
MAX_ARTIFACT_READ_BYTES = 2 * 1024 * 1024

_SECRET_PATTERN = re.compile(
    r"(?i)(sk-[a-zA-Z0-9_-]{12,}|Bearer\s+[a-zA-Z0-9._-]{12,}|api[_-]?key[\"']?\s*[:=]\s*[\"']?[a-zA-Z0-9._-]{12,})"
)


def parse_iso_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    # Truncate nanoseconds to microseconds for Python's fromisoformat across versions.
    match = re.match(r"^(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})\.(\d+)([+-]\d{2}:\d{2})?$", normalized)
    if match:
        base, frac, tz = match.groups()
        frac = (frac[:6]).ljust(6, "0")
        normalized = f"{base}.{frac}{tz or ''}"
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def redact_secrets(text: str) -> str:
    return _SECRET_PATTERN.sub("[REDACTED]", text)


def safe_resolve_under(base_dir: Path, relative_path: str) -> Path:
    """Resolve relative_path inside base_dir, rejecting traversal and symlinks."""
    if not relative_path or relative_path.startswith("/") or "\x00" in relative_path:
        raise ValueError("Invalid artifact path")
    base_resolved = base_dir.resolve()
    candidate = (base_resolved / relative_path).resolve()
    if base_resolved != candidate and base_resolved not in candidate.parents:
        raise ValueError("Artifact path escapes run directory")
    if candidate.is_symlink():
        raise ValueError("Symlink artifacts are not permitted")
    return candidate


def read_json_file(path: Path) -> dict[str, Any] | list[Any] | None:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError):
        return None


def read_jsonl_file(path: Path, max_lines: int | None = None) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    records: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                line = line.strip()
                if not line:
                    continue
                try:
                    parsed = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(parsed, dict):
                    records.append(parsed)
                    if max_lines is not None and len(records) >= max_lines:
                        break
    except OSError:
        return records
    return records


def read_text_preview(path: Path, max_bytes: int = MAX_PREVIEW_BYTES) -> str | None:
    if not path.is_file():
        return None
    try:
        with path.open("rb") as handle:
            chunk = handle.read(max_bytes + 1)
    except OSError:
        return None
    truncated = len(chunk) > max_bytes
    text = chunk[:max_bytes].decode("utf-8", errors="replace")
    text = redact_secrets(text)
    if truncated:
        text += "\n... [truncated]"
    return text


def is_sensitive_artifact(relative_path: str) -> bool:
    parts = Path(relative_path).parts
    if not parts:
        return False
    return parts[-1] in SENSITIVE_FILENAMES


def classify_artifact_category(relative_path: str) -> str:
    parts = Path(relative_path).parts
    if not parts:
        return "lifecycle"
    if parts[0] == "infrastructure":
        return "infrastructure"
    if len(parts) == 1:
        return "lifecycle"
    for section in ("bridge", "monitor", "evaluation", "harness", "sandbox", "evaluation-sandbox"):
        if section in parts:
            return "sandbox" if section == "evaluation-sandbox" else section
    return "lifecycle"


def list_run_artifacts(run_dir: Path) -> list[ArtifactRef]:
    if not run_dir.is_dir():
        return []
    refs: list[ArtifactRef] = []
    for path in sorted(run_dir.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        rel = path.relative_to(run_dir).as_posix()
        try:
            size = path.stat().st_size
        except OSError:
            size = None
        refs.append(
            ArtifactRef(
                label=rel,
                relative_path=rel,
                category=classify_artifact_category(rel),
                sensitive=is_sensitive_artifact(rel),
                size_bytes=size,
            )
        )
    return refs


def parse_evaluation_detail(
    task_dir: Path,
    eval_block: dict[str, Any] | None = None,
) -> EvaluationDetail:
    eval_dir = task_dir / "evaluation"
    eval_block = eval_block or {}
    status = str(eval_block.get("status") or ("succeeded" if (eval_dir / "reward.txt").is_file() else "not_run"))
    verifier_status = eval_block.get("verifier_status")
    score = eval_block.get("score")
    reward = eval_block.get("reward")
    duration_ns = eval_block.get("duration")
    duration_ms = float(duration_ns) / 1e6 if isinstance(duration_ns, (int, float)) else None

    if reward is None and (eval_dir / "reward.txt").is_file():
        raw_reward = read_text_preview(eval_dir / "reward.txt", max_bytes=128)
        if raw_reward is not None:
            with contextlib.suppress(ValueError):
                reward = float(raw_reward.strip())

    checks: list[VerifierCheck] = []
    ctrf = read_json_file(eval_dir / "ctrf.json")
    if isinstance(ctrf, dict):
        results = ctrf.get("results") or {}
        tests = results.get("tests") or []
        if isinstance(tests, list):
            for item in tests:
                if not isinstance(item, dict):
                    continue
                raw_status = str(item.get("status") or "other").lower()
                norm_status = raw_status if raw_status in {"passed", "failed", "skipped"} else "other"
                dur = item.get("duration")
                checks.append(
                    VerifierCheck(
                        name=str(item.get("name") or "unnamed-check"),
                        status=norm_status,
                        duration_ms=float(dur) if isinstance(dur, (int, float)) else None,
                        message=item.get("message"),
                        trace=item.get("trace"),
                    )
                )

    return EvaluationDetail(
        status=status,
        verifier_status=str(verifier_status) if verifier_status is not None else None,
        score=float(score) if isinstance(score, (int, float)) else None,
        reward=float(reward) if isinstance(reward, (int, float)) else None,
        duration_ms=duration_ms,
        checks=checks,
        stdout_preview=read_text_preview(eval_dir / "stdout.log", max_bytes=32768),
        stderr_preview=read_text_preview(eval_dir / "stderr.log", max_bytes=32768),
    )


def discover_task_dirs(run_dir: Path) -> list[Path]:
    """Return task directories inside a run folder (excluding infrastructure/sglang)."""
    if not run_dir.is_dir():
        return []
    reserved = {"infrastructure", "sglang"}
    result: list[Path] = []
    for child in sorted(run_dir.iterdir()):
        if not child.is_dir() or child.name in reserved or child.name.startswith("."):
            continue
        if any((child / sub).exists() for sub in ("bridge", "harness", "monitor", "sandbox", "evaluation")):
            result.append(child)
    return result
