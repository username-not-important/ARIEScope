"""Tests for profile overrides and private credential isolation in RunLauncher."""

from __future__ import annotations

import json
from pathlib import Path

from app.config import Settings
from app.models.schemas import LaunchRunRequest
from app.services.launcher import RunLauncher, build_effective_profile
from app.services.profiles import ProfileCatalog


def test_effective_profile_never_persists_api_key_value(tmp_path: Path) -> None:
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    base_path = profiles_dir / "sample.json"
    base_profile = {
        "name": "openclaw-tb2-fix-git-deepseek",
        "versions_file": "../configs/versions.json",
        "execution": {"concurrency": 1},
        "benchmark": {"type": "terminalbench2", "tasks": ["fix-git"]},
        "harness": {"type": "openclaw"},
        "bridge": {"type": "openclaw-ssh", "mode": "managed"},
        "model": {"id": "deepseek-chat", "api_key_env": "DEEPSEEK_API_KEY"},
    }
    base_path.write_text(json.dumps(base_profile))

    req = LaunchRunRequest(
        profile_id="profiles:sample.json",
        run_name="custom-research-run",
        harness_type="hermes",
        tasks=["fix-git", "other-task"],
        model_id="gpt-4o-mini",
        api_key_env="GAPGPT_API_KEY",
        api_key_value="sk-super-secret-value-999999",
    )
    effective, modified = build_effective_profile(base_profile, base_path, req)
    assert modified is True
    assert effective["name"] == "custom-research-run"
    assert effective["harness"]["type"] == "hermes"
    assert effective["bridge"]["type"] == "hermes-ssh"
    assert effective["benchmark"]["tasks"] == ["fix-git", "other-task"]
    assert effective["model"]["id"] == "gpt-4o-mini"
    assert effective["model"]["api_key_env"] == "GAPGPT_API_KEY"
    serialized = json.dumps(effective)
    assert "sk-super-secret-value-999999" not in serialized


def test_launch_fails_fast_when_external_api_key_missing(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("MISSING_TEST_KEY", raising=False)
    profiles_dir = tmp_path / "profiles"
    profiles_dir.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "aries").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "aries").chmod(0o755)

    (profiles_dir / "ext.json").write_text(
        json.dumps(
            {
                "name": "ext-test",
                "benchmark": {"type": "terminalbench2", "tasks": ["fix-git"]},
                "harness": {"type": "openclaw"},
                "runtime": {"backend": "openai", "mode": "external"},
                "model": {
                    "id": "gpt-4o-mini",
                    "base_url": "https://api.example.com/v1",
                    "api_key_env": "MISSING_TEST_KEY",
                },
            }
        )
    )
    settings = Settings(
        aries_root=tmp_path,
        runs_dir=tmp_path / "runs",
        profiles_dir=profiles_dir,
        cache_dir=tmp_path / ".cache",
        bin_dir=bin_dir,
        database_url="postgresql://unused",
        phoenix_ui_url=None,
        cors_origins=(),
        tail_poll_interval_seconds=0.1,
    )
    launcher = RunLauncher(settings, ProfileCatalog(settings), indexer=None)  # type: ignore[arg-type]
    try:
        launcher.launch(LaunchRunRequest(profile_id="profiles:ext.json"))
        raise AssertionError("expected ValueError for missing credential")
    except ValueError as exc:
        assert "MISSING_TEST_KEY" in str(exc)

