"""Uvicorn entrypoint for the ARIES Research Dashboard backend."""

from __future__ import annotations

import os

import uvicorn

from app.main import app  # noqa: F401


def run() -> None:
    host = os.environ.get("ARIES_DASHBOARD_HOST", "127.0.0.1")
    port = int(os.environ.get("ARIES_DASHBOARD_PORT", "8450"))
    reload_enabled = os.environ.get("ARIES_DASHBOARD_RELOAD", "false").lower() == "true"
    uvicorn.run("app.main:app", host=host, port=port, reload=reload_enabled)


if __name__ == "__main__":
    run()

