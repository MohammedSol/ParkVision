"""Public read models for version 1."""

from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from parkvision.contracts.occupancy import OccupancyStatus
from parkvision.inference.contracts import CameraStatus, WorkerStatus


class Ready(BaseModel):
    status: Literal["ready"] = "ready"


class ErrorResponse(BaseModel):
    detail: str


class CameraResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    enabled: bool
    created_at: AwareDatetime


class SpaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    camera_id: str
    roi_id: str
    polygon: list[list[int]]
    active: bool


class StateResponse(BaseModel):
    roi_id: str
    status: OccupancyStatus
    confidence: float = Field(ge=0, le=1)
    evidence: str


class SnapshotResponse(BaseModel):
    id: int
    pipeline_version: str
    camera_id: str
    timestamp: AwareDatetime
    states: dict[str, StateResponse]
    occupied_count: int
    known_count: int
    unknown_count: int
    occupancy_ratio: float | None = Field(ge=0, le=1)


class LatestResponse(SnapshotResponse):
    source: Literal["last_saved"] = "last_saved"
    is_stale: bool | None = Field(
        default=None,
        description="Null means unknown freshness, never live data.",
    )


class HistoryResponse(BaseModel):
    items: list[SnapshotResponse]
    limit: int
    offset: int


class WorkerResponse(BaseModel):
    camera_id: str
    worker_status: WorkerStatus | None
    camera_status: CameraStatus | None
    last_heartbeat: AwareDatetime | None
    heartbeat_stale: bool | None
    last_frame_at: AwareDatetime | None
    observation_at: AwareDatetime | None
    pipeline_version: str | None
    is_stale: bool | None
    stale_after_seconds: int
    last_error: str | None
