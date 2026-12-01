"""Tests for Postgres-backed encrypted LLM Base URL and API key settings."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def test_llm_settings_crud_encryption_and_masking() -> None:
    settings = Settings.from_env()
    app = create_app(settings)
    with TestClient(app) as client:
        create_resp = client.post(
            "/api/settings/llm",
            json={
                "name": "test-gapgpt-provider",
                "base_url": "https://api.gapgpt.ir/v1/",
                "api_key_env": "TEST_GAPGPT_KEY",
                "default_model": "gpt-4o-mini",
                "api_key": "sk-secret-value-1234567890",
                "is_default": True,
            },
        )
        assert create_resp.status_code == 200
        created = create_resp.json()
        sid = created["id"]
        assert created["base_url"] == "https://api.gapgpt.ir/v1"
        assert created["has_api_key"] is True
        assert created["api_key_masked"] == "sk-••••7890"
        assert "123456" not in str(created)

        # Updating base_url without re-sending api_key preserves the encrypted key
        update_resp = client.put(
            f"/api/settings/llm/{sid}",
            json={
                "name": "test-gapgpt-provider",
                "base_url": "https://api.gapgpt.ir/v1",
                "api_key_env": "TEST_GAPGPT_KEY",
                "default_model": "gpt-4o",
                "is_default": True,
            },
        )
        assert update_resp.status_code == 200
        assert update_resp.json()["has_api_key"] is True
        assert update_resp.json()["default_model"] == "gpt-4o"

        # Clean up test row
        del_resp = client.delete(f"/api/settings/llm/{sid}")
        assert del_resp.status_code == 200
        assert del_resp.json()["deleted"] is True


def test_llm_settings_test_endpoint_rejects_missing_key() -> None:
    settings = Settings.from_env()
    app = create_app(settings)
    with TestClient(app) as client:
        resp = client.post(
            "/api/settings/llm/test",
            json={"base_url": "https://api.example.com/v1", "default_model": "gpt-4o-mini"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ok"] is False
        assert body["category"] == "credential_missing"

