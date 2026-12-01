"""Symmetric encryption helper for storing API keys safely at rest in Postgres."""

from __future__ import annotations

import os
from pathlib import Path

from cryptography.fernet import Fernet


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    stripped = value.strip()
    if len(stripped) <= 8:
        return "••••"
    return f"{stripped[:3]}••••{stripped[-4:]}"


class SecretCipher:
    """Encrypts and decrypts API keys using a local 0600 key or ARIES_DASHBOARD_SECRET_KEY."""

    def __init__(self, cache_dir: Path) -> None:
        env_key = os.environ.get("ARIES_DASHBOARD_SECRET_KEY", "").strip()
        if env_key:
            self._fernet = Fernet(env_key.encode("utf-8"))
            return

        cache_dir.mkdir(parents=True, exist_ok=True)
        key_path = cache_dir / "dashboard-secrets.key"
        if key_path.is_file():
            raw = key_path.read_bytes().strip()
        else:
            raw = Fernet.generate_key()
            fd = os.open(key_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, raw + b"\n")
            finally:
                os.close(fd)
            os.chmod(key_path, 0o600)
        self._fernet = Fernet(raw)

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")

    def decrypt(self, ciphertext: str) -> str:
        return self._fernet.decrypt(ciphertext.encode("ascii")).decode("utf-8")

