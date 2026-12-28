from fastapi import APIRouter, Request

from parkvision_api.routers import analytics, cameras, frames, history, occupancy
from parkvision_api.schemas import Health, ServiceInfo
from parkvision_api.schemas.business import ErrorResponse

router = APIRouter()


@router.get("/")
def index(request: Request) -> ServiceInfo:
    return ServiceInfo(version=request.app.version)


@router.get("/health")
def health(request: Request) -> Health:
    return Health(version=request.app.version)


v1 = APIRouter(
    prefix="/api/v1",
    responses={code: {"model": ErrorResponse} for code in (404, 409, 500, 503)},
)
v1.include_router(cameras.router)
v1.include_router(occupancy.router)
v1.include_router(history.router)
v1.include_router(analytics.router)
v1.include_router(frames.router)
router.include_router(v1)
