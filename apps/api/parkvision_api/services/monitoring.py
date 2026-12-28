"""Conservative freshness of stored captures and last reported process states."""

from datetime import UTC, datetime

from parkvision.inference.contracts import CameraStatus, WorkerStatus
from parkvision.storage.models import WorkerState
from parkvision.storage.repositories import ParkingRepository
from parkvision_api.schemas.business import WorkerResponse


def expired(timestamp: datetime, timeout: int, now: datetime) -> bool:
    return not 0 <= (now - timestamp).total_seconds() < timeout


def freshness(
    state: WorkerState | None,
    timestamp: datetime | None,
    timeout: int,
    now: datetime | None = None,
    *,
    enabled: bool = True,
) -> bool | None:
    if timestamp is not None and not enabled:
        return True
    if state is None or timestamp is None:
        return None
    now = now or datetime.now(UTC)
    return (
        state.status != WorkerStatus.RUNNING
        or state.camera_status != CameraStatus.ONLINE
        or state.last_error is not None
        or state.last_frame_at != timestamp
        or expired(state.last_heartbeat, timeout, now)
        or expired(timestamp, timeout, now)
    )


def worker_status(
    repo: ParkingRepository, camera_id: str, timeout: int
) -> WorkerResponse:
    state = repo.worker_state(camera_id)
    latest = repo.latest(camera_id)
    timestamp = latest.snapshot.timestamp if latest else None
    now = datetime.now(UTC)
    return WorkerResponse(
        camera_id=camera_id,
        worker_status=state.status if state else None,
        camera_status=state.camera_status if state else None,
        last_heartbeat=state.last_heartbeat if state else None,
        heartbeat_stale=expired(state.last_heartbeat, timeout, now) if state else None,
        last_frame_at=state.last_frame_at if state else None,
        last_error=state.last_error if state else None,
        observation_at=timestamp,
        pipeline_version=latest.pipeline_version if latest else None,
        stale_after_seconds=timeout,
        is_stale=freshness(
            state, timestamp, timeout, now, enabled=repo.get_camera(camera_id).enabled
        ),
    )
