from fastapi import APIRouter, Request

from parkvision_api.schemas import Health, ServiceInfo

router = APIRouter()


@router.get("/")
def index(request: Request) -> ServiceInfo:
    return ServiceInfo(version=request.app.version)


@router.get("/health")
def health(request: Request) -> Health:
    return Health(version=request.app.version)
