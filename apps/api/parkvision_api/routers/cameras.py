from fastapi import APIRouter, Response

from parkvision_api.dependencies import Repository, StaleAfter
from parkvision_api.schemas.business import (
    CameraResponse,
    Ready,
    SpaceResponse,
    WorkerResponse,
)
from parkvision_api.services import parking
from parkvision_api.services.monitoring import worker_status

router = APIRouter()


@router.get("/health/ready", tags=["Health"])
def readiness(repo: Repository) -> Ready:
    """Check SQLite connectivity and presence of the business tables."""
    return parking.readiness(repo)


@router.get("/cameras", tags=["Cameras"])
def cameras(repo: Repository) -> list[CameraResponse]:
    return parking.cameras(repo)


@router.get("/cameras/{id}", tags=["Cameras"])
def camera(id: str, repo: Repository) -> CameraResponse:
    return parking.camera(repo, id)


@router.get("/cameras/{id}/spaces", tags=["Cameras"])
def spaces(id: str, repo: Repository) -> list[SpaceResponse]:
    return parking.spaces(repo, id)


@router.get("/cameras/{id}/status", tags=["Cameras"])
def status(
    id: str, repo: Repository, timeout: StaleAfter, response: Response
) -> WorkerResponse:
    """Last reported states. Check heartbeat_stale before trusting RUNNING or ONLINE."""
    response.headers["Cache-Control"] = "no-store"
    return worker_status(repo, id, timeout)
