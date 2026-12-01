"""FastAPI application factory for the ARIES Research Dashboard backend."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import profiles, runs, stream
from app.config import Settings
from app.db.connection import Database
from app.db.repository import RunRepository
from app.services.indexer import RunIndexer
from app.services.launcher import RunLauncher
from app.services.profiles import ProfileCatalog


def create_app(settings: Settings | None = None) -> FastAPI:
    cfg = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        db = Database(cfg.database_url)
        db.open()
        repo = RunRepository(db)
        indexer = RunIndexer(cfg, repo)
        catalog = ProfileCatalog(cfg)
        launcher = RunLauncher(cfg, catalog, indexer)

        application.state.settings = cfg
        application.state.db = db
        application.state.repo = repo
        application.state.indexer = indexer
        application.state.catalog = catalog
        application.state.launcher = launcher

        # Initial read-only sync of runs/ into Postgres
        indexer.reindex_all()
        try:
            yield
        finally:
            db.close()

    application = FastAPI(
        title="ARIES Research Dashboard API",
        version="0.1.0",
        lifespan=lifespan,
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get("/api/health")
    def health() -> dict[str, object]:
        return {
            "status": "ok",
            "runs_dir": str(cfg.runs_dir),
            "phoenix_ui_url": cfg.phoenix_ui_url,
        }

    application.include_router(profiles.router)
    application.include_router(stream.router)
    application.include_router(runs.router)
    return application


app = create_app()

