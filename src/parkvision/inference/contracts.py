"""Lifecycle states reported by the camera and worker."""

from datetime import datetime
from enum import StrEnum
from typing import Protocol

from parkvision.contracts.occupancy import OccupancySnapshot


class CameraStatus(StrEnum):
    ONLINE = "ONLINE"
    OFFLINE = "OFFLINE"
    RECONNECTING = "RECONNECTING"


class WorkerStatus(StrEnum):
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    ERROR = "ERROR"


class SourceUnavailableError(RuntimeError):
    """The provider has no usable observation."""


class PredictionProvider(Protocol):
    pipeline_version: str

    def predict(
        self, camera_id: str, roi_ids: tuple[str, ...], timestamp: datetime
    ) -> OccupancySnapshot:
        """Return one complete capture or raise SourceUnavailableError."""
        ...

    def close(self) -> None: ...


YOLO_PIPELINE = "yolov8s-iou-v1-temporal3"


MANAGED_PIPELINES = {
    f"yolov8s-iou-v1-{kind}-t{n}"
    for kind in ("replay", "phone", "ip")
    for n in (1, 2, 3)
}


class EndOfRecording(SourceUnavailableError):
    """Normal end of a finite recording after at least one frame."""


class CameraProvider:
    """Optional capability for providers retaining the last decoded image."""

    def validate_polygons(self, polygons: dict[str, list[list[int]]]) -> None:
        raise NotImplementedError

    def render(self, snapshot: OccupancySnapshot, key: int) -> bytes:
        raise NotImplementedError
