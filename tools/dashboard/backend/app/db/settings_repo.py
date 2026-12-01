"""Postgres repository for persisted LLM Base URL + encrypted API key settings."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from app.core.secrets import SecretCipher, mask_secret
from app.db.connection import Database
from app.models.schemas import LLMSettingOut, LLMSettingUpsertRequest


@dataclass(frozen=True)
class ResolvedLLMCredential:
    setting_id: str
    name: str
    base_url: str
    api_key_env: str
    default_model: str | None
    api_key: str | None


class SettingsRepository:
    def __init__(self, db: Database, cipher: SecretCipher) -> None:
        self._db = db
        self._cipher = cipher

    def list_llm_settings(self) -> list[LLMSettingOut]:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, base_url, api_key_env, default_model,
                       api_key_ciphertext, api_key_masked, is_default, updated_at
                FROM llm_settings
                ORDER BY is_default DESC, name ASC
                """
            )
            rows = cur.fetchall()
        return [self._row_to_out(r) for r in rows]

    def get_llm_setting(self, setting_id: str) -> LLMSettingOut | None:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, base_url, api_key_env, default_model,
                       api_key_ciphertext, api_key_masked, is_default, updated_at
                FROM llm_settings WHERE id = %s
                """,
                (setting_id,),
            )
            row = cur.fetchone()
        return self._row_to_out(row) if row else None

    def upsert_llm_setting(
        self,
        payload: LLMSettingUpsertRequest,
        *,
        setting_id: str | None = None,
    ) -> LLMSettingOut:
        name = payload.name.strip()
        base_url = payload.base_url.strip().rstrip("/")
        api_key_env = payload.api_key_env.strip()
        default_model = payload.default_model.strip() if payload.default_model and payload.default_model.strip() else None

        if not name:
            raise ValueError("Setting name is required.")
        if not base_url or not (base_url.startswith("http://") or base_url.startswith("https://")):
            raise ValueError("Base URL must start with http:// or https://")
        if not api_key_env:
            raise ValueError("API key environment variable name is required.")

        with self._db.pool.connection() as conn, conn.cursor() as cur:
            existing: dict[str, Any] | None = None
            if setting_id:
                cur.execute("SELECT * FROM llm_settings WHERE id = %s", (setting_id,))
                existing = cur.fetchone()
                if existing is None:
                    raise KeyError(f"LLM setting not found: {setting_id}")
            else:
                cur.execute("SELECT * FROM llm_settings WHERE name = %s", (name,))
                existing = cur.fetchone()

            target_id = existing["id"] if existing else f"llm-{uuid.uuid4().hex[:10]}"

            if payload.clear_api_key:
                ciphertext = None
                masked = None
            elif payload.api_key and payload.api_key.strip():
                plain = payload.api_key.strip()
                ciphertext = self._cipher.encrypt(plain)
                masked = mask_secret(plain)
            elif existing is not None:
                ciphertext = existing.get("api_key_ciphertext")
                masked = existing.get("api_key_masked")
            else:
                ciphertext = None
                masked = None

            if payload.is_default:
                cur.execute("UPDATE llm_settings SET is_default = FALSE WHERE id <> %s", (target_id,))

            cur.execute(
                """
                INSERT INTO llm_settings (
                    id, name, base_url, api_key_env, default_model,
                    api_key_ciphertext, api_key_masked, is_default, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, NOW()
                )
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    base_url = EXCLUDED.base_url,
                    api_key_env = EXCLUDED.api_key_env,
                    default_model = EXCLUDED.default_model,
                    api_key_ciphertext = EXCLUDED.api_key_ciphertext,
                    api_key_masked = EXCLUDED.api_key_masked,
                    is_default = EXCLUDED.is_default,
                    updated_at = NOW()
                RETURNING id, name, base_url, api_key_env, default_model,
                          api_key_ciphertext, api_key_masked, is_default, updated_at
                """,
                (
                    target_id,
                    name,
                    base_url,
                    api_key_env,
                    default_model,
                    ciphertext,
                    masked,
                    bool(payload.is_default),
                ),
            )
            saved = cur.fetchone()
            conn.commit()
        assert saved is not None
        return self._row_to_out(saved)

    def set_default(self, setting_id: str) -> LLMSettingOut:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute("SELECT id FROM llm_settings WHERE id = %s", (setting_id,))
            if cur.fetchone() is None:
                raise KeyError(f"LLM setting not found: {setting_id}")
            cur.execute("UPDATE llm_settings SET is_default = (id = %s), updated_at = NOW()", (setting_id,))
            cur.execute(
                """
                SELECT id, name, base_url, api_key_env, default_model,
                       api_key_ciphertext, api_key_masked, is_default, updated_at
                FROM llm_settings WHERE id = %s
                """,
                (setting_id,),
            )
            row = cur.fetchone()
            conn.commit()
        assert row is not None
        return self._row_to_out(row)

    def delete_llm_setting(self, setting_id: str) -> bool:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM llm_settings WHERE id = %s", (setting_id,))
            deleted = cur.rowcount > 0
            conn.commit()
        return deleted

    def has_key_for_env(self, api_key_env: str | None) -> bool:
        if not api_key_env:
            return False
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT 1 FROM llm_settings
                WHERE api_key_env = %s AND api_key_ciphertext IS NOT NULL
                LIMIT 1
                """,
                (api_key_env,),
            )
            return cur.fetchone() is not None

    def resolve_for_launch(
        self,
        *,
        setting_id: str | None = None,
        api_key_env: str | None = None,
        base_url: str | None = None,
    ) -> ResolvedLLMCredential | None:
        with self._db.pool.connection() as conn, conn.cursor() as cur:
            row: dict[str, Any] | None = None
            if setting_id:
                cur.execute("SELECT * FROM llm_settings WHERE id = %s", (setting_id,))
                row = cur.fetchone()
            elif api_key_env:
                cur.execute(
                    """
                    SELECT * FROM llm_settings
                    WHERE api_key_env = %s AND api_key_ciphertext IS NOT NULL
                    ORDER BY (base_url = %s) DESC, is_default DESC, updated_at DESC
                    LIMIT 1
                    """,
                    (api_key_env, (base_url or "").rstrip("/")),
                )
                row = cur.fetchone()

        if row is None:
            return None
        ciphertext = row.get("api_key_ciphertext")
        plain = self._cipher.decrypt(ciphertext) if ciphertext else None
        return ResolvedLLMCredential(
            setting_id=row["id"],
            name=row["name"],
            base_url=row["base_url"],
            api_key_env=row["api_key_env"],
            default_model=row.get("default_model"),
            api_key=plain,
        )

    @staticmethod
    def _row_to_out(row: dict[str, Any]) -> LLMSettingOut:
        updated_at = row.get("updated_at")
        return LLMSettingOut(
            id=row["id"],
            name=row["name"],
            base_url=row["base_url"],
            api_key_env=row["api_key_env"],
            default_model=row.get("default_model"),
            has_api_key=bool(row.get("api_key_ciphertext")),
            api_key_masked=row.get("api_key_masked"),
            is_default=bool(row.get("is_default")),
            updated_at=updated_at.isoformat() if updated_at else None,
        )

