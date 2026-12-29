"""Synthetic observations only. No camera access or model loading."""

from datetime import datetime

from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)


class MockProvider:
    pipeline_version = "mock-v1"

    def __init__(self) -> None:
        self.step = 0

    def predict(
        self, camera_id: str, roi_ids: tuple[str, ...], timestamp: datetime
    ) -> OccupancySnapshot:
        occupied = self.step % (len(roi_ids) + 1)
        states = {}
        for i, roi in enumerate(sorted(roi_ids)):
            status = OccupancyStatus.OCCUPIED if i < occupied else OccupancyStatus.FREE
            if self.step % 4 == 1 and i == len(roi_ids) - 1 and i >= occupied:
                status = OccupancyStatus.UNKNOWN
            states[roi] = OccupancyState(
                roi, status, 0.0 if status == OccupancyStatus.UNKNOWN else 1.0, "mock"
            )
        self.step += 1
        return OccupancySnapshot(camera_id, timestamp, states)

    def close(self) -> None:
        pass
