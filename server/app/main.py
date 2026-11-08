"""와인일기 API 서버.

실행: uvicorn app.main:create_app --factory --port 8000
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from . import APP_VERSION
from .api import ai_usage, cellar, export, health, insights, lookup, media, search, stats, tastings, uploads, wines
from .config import Settings, get_settings
from .db import make_engine, migrate
from .services.ai import build_providers
from .services.jobs import JobRunner
from .services.pipeline import make_handlers
from .web import register_web

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = make_engine(settings.db_path)
    providers = build_providers(settings)
    runner = JobRunner(engine, make_handlers(providers, settings), poll_seconds=settings.job_poll_seconds)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        migrate(settings.db_url)
        if settings.worker_enabled:
            runner.start()
        try:
            yield
        finally:
            runner.stop()
            engine.dispose()

    app = FastAPI(
        title="wine-diary",
        version=APP_VERSION,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        redoc_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.providers = providers
    app.state.runner = runner

    for module in (health, tastings, uploads, wines, media, ai_usage, lookup, search, cellar, stats, insights, export):
        app.include_router(module.router)
    register_web(app, settings.web_dist)  # 반드시 마지막
    return app
