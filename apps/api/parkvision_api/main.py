import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from parkvision.storage.database import create_sqlite_engine
from parkvision_api.config import Settings
from parkvision_api.handlers import register_handlers
from parkvision_api.routers import router
from parkvision_api.routers.image_analysis import (
    router as image_analysis_router,
)
from parkvision_api.routers.sources import router as source_router
from parkvision_api.routers.video_analysis import router as video_router
from parkvision_api.services.image_analysis import ImageAnalysisService
from parkvision_api.services.source_manager import SourceManager
from parkvision_api.services.video_analysis import VideoService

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
        images = ImageAnalysisService(settings.image_analysis_config)
        app.state.image_analysis = images if settings.image_analysis_enabled else None
        videos = (
            VideoService(settings, images) if settings.video_analysis_enabled else None
        )
        app.state.video_analysis = videos
        manager = (
            SourceManager(settings, app.state.engine, images, videos)
            if (
                settings.camera_management_enabled
                and videos
                and app.state.engine is not None
            )
            else None
        )
        app.state.sources = manager
        try:
            yield
        finally:
            try:
                if manager:
                    manager.close()
                if videos:
                    videos.close()
                images.close()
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
        allow_methods=["GET", "POST", "DELETE"],
        expose_headers=[
            "X-Snapshot-Id",
            "X-Frame-Timestamp",
            "X-Pipeline-Version",
            "X-Frame-Synthetic",
            "X-Vision-Owner",
        ],
    )
    register_handlers(app)
    app.include_router(router)
    app.include_router(image_analysis_router, prefix="/api/v1")
    app.include_router(video_router, prefix="/api/v1")
    app.include_router(source_router, prefix="/api/v1")
    return app


app = create_app()
