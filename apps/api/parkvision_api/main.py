import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from parkvision.storage.database import create_sqlite_engine
from parkvision_api.config import Settings
from parkvision_api.handlers import register_handlers
from parkvision_api.routers import router

logger = logging.getLogger("uvicorn.error.parkvision")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.setLevel(settings.log_level)
        logger.info("Starting parkvision-api %s", app.version)
        try:
            app.state.engine = create_sqlite_engine(settings.database_path)
        except OSError:
            logger.exception("Cannot initialize SQLite path")
            app.state.engine = None
        try:
            yield
        finally:
            if app.state.engine is not None:
                app.state.engine.dispose()

    app = FastAPI(
        title="ParkVision — Real-Time Parking Occupancy Detection & Analytics",
        version=settings.version,
        lifespan=lifespan,
    )
    app.state.frames_dir = settings.frames_dir.resolve()
    app.state.stale_after_seconds = settings.worker_stale_after_seconds
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET"],
        expose_headers=[
            "X-Snapshot-Id",
            "X-Frame-Timestamp",
            "X-Pipeline-Version",
            "X-Frame-Synthetic",
        ],
    )
    register_handlers(app)
    app.include_router(router)
    return app


app = create_app()
