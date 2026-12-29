"""Read operations for camera configuration and stored captures."""

from datetime import datetime

from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError

from parkvision.storage.errors import StorageUnavailableError
from parkvision.storage.models import Base
from parkvision.storage.repositories import ParkingRepository, StoredSnapshot
from parkvision_api.schemas.business import (
    CameraResponse,
    HistoryResponse,
    LatestResponse,
    Ready,
    SnapshotResponse,
    SpaceResponse,
)
from parkvision_api.services.monitoring import freshness


def readiness(repo: ParkingRepository) -> Ready:
    try:
        tables = inspect(repo.engine).get_table_names()
    except SQLAlchemyError as exc:
        raise StorageUnavailableError("Schema unavailable") from exc
    if not set(Base.metadata.tables).issubset(tables):
        raise StorageUnavailableError("Schema incomplete")
    return Ready()


def cameras(repo: ParkingRepository) -> list[CameraResponse]:
    return [CameraResponse.model_validate(c) for c in repo.list_cameras()]


def camera(repo: ParkingRepository, camera_id: str) -> CameraResponse:
    return CameraResponse.model_validate(repo.get_camera(camera_id))


def spaces(repo: ParkingRepository, camera_id: str) -> list[SpaceResponse]:
    return [SpaceResponse.model_validate(s) for s in repo.list_spaces(camera_id)]


def _snapshot(record: StoredSnapshot) -> SnapshotResponse:
    return SnapshotResponse(
        id=record.id,
        pipeline_version=record.pipeline_version,
        **record.snapshot.to_dict(),
    )


def latest(
    repo: ParkingRepository, camera_id: str, timeout: int
) -> LatestResponse | None:
    record = repo.latest(camera_id)
    if record is None:
        return None
    state = repo.worker_state(camera_id)
    return LatestResponse(
        **_snapshot(record).model_dump(),
        is_stale=freshness(
            state,
            record.snapshot.timestamp,
            timeout,
            enabled=repo.get_camera(camera_id).enabled,
        ),
    )


def history(
    repo: ParkingRepository,
    camera_id: str,
    *,
    start: datetime | None,
    end: datetime | None,
    limit: int,
    offset: int,
) -> HistoryResponse:
    records = repo.history(camera_id, start=start, end=end, limit=limit, offset=offset)
    return HistoryResponse(
        items=[_snapshot(r) for r in records], limit=limit, offset=offset
    )
