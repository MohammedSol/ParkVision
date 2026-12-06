import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from parkvision_api.config import Settings
from parkvision_api.routers import router

logger = logging.getLogger("uvicorn.error.parkvision")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logger.setLevel(settings.log_level)
        logger.info("Starting parkvision-api %s", app.version)
        yield

    app = FastAPI(
        title="ParkVision — Real-Time Parking Occupancy Detection & Analytics",
        version=settings.version,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware, allow_origins=settings.cors_origins, allow_methods=["GET"]
    )
    app.include_router(router)
    return app


app = create_app()
