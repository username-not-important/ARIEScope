"""Runtime configuration for the ARIES Research Dashboard backend."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _default_aries_root() -> Path:
    # tools/dashboard/backend/app/config.py -> repo root is 4 parents up
    return Path(__file__).resolve().parents[4]


@dataclass(frozen=True)
class Settings:
    aries_root: Path
    runs_dir: Path
    profiles_dir: Path
    cache_dir: Path
    bin_dir: Path
    database_url: str
    phoenix_ui_url: str | None
    cors_origins: tuple[str, ...]
    tail_poll_interval_seconds: float

    @classmethod
    def from_env(cls) -> Settings:
        root = Path(os.environ.get("ARIES_ROOT", str(_default_aries_root()))).resolve()
        runs_dir = Path(os.environ.get("ARIES_RUNS_DIR", str(root / "runs"))).resolve()
        profiles_dir = Path(os.environ.get("ARIES_PROFILES_DIR", str(root / "profiles"))).resolve()
        cache_dir = Path(os.environ.get("ARIES_CACHE_DIR", str(root / ".cache"))).resolve()
        bin_dir = Path(os.environ.get("ARIES_BIN_DIR", str(root / "bin"))).resolve()
        database_url = os.environ.get(
            "ARIES_DASHBOARD_DATABASE_URL",
            "postgresql://aries:aries@127.0.0.1:5433/aries_dashboard",
        )
        phoenix_ui_url = os.environ.get("ARIES_PHOENIX_UI_URL") or None
        raw_origins = os.environ.get(
            "ARIES_DASHBOARD_CORS_ORIGINS",
            "http://127.0.0.1:5174,http://localhost:5174",
        )
        cors_origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())
        poll_interval = float(os.environ.get("ARIES_TAIL_POLL_INTERVAL", "0.35"))
        return cls(
            aries_root=root,
            runs_dir=runs_dir,
            profiles_dir=profiles_dir,
            cache_dir=cache_dir,
            bin_dir=bin_dir,
            database_url=database_url,
            phoenix_ui_url=phoenix_ui_url,
            cors_origins=cors_origins,
            tail_poll_interval_seconds=poll_interval,
        )

