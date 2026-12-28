"""Associate detections and classifications with parking-space ROI polygons."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

import numpy as np
import shapely
from shapely.geometry import Polygon
from shapely.geometry import box as shapely_box

from parkvision.common import Detection
from parkvision.models import OccupancyPrediction
from parkvision.roi import Resolution, Roi, RoiSet


class OccupancyStatus(StrEnum):
    """Published state for one parking-space ROI."""

    FREE = "FREE"
    OCCUPIED = "OCCUPIED"
    UNKNOWN = "UNKNOWN"


@dataclass(frozen=True, slots=True)
class OccupancyPolicy:
    """Thresholds and temporal validation used by the occupancy engine."""

    overlap_threshold: float = 0.10
    occupied_threshold: float = 0.50
    free_threshold: float = 0.50
    confirmation_frames: int = 3
    unknown_confirmation_frames: int = 1

    def __post_init__(self) -> None:
        for name in ("overlap_threshold", "occupied_threshold", "free_threshold"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not 0 <= value <= 1:
                raise ValueError(f"{name} must be between zero and one")
        if self.occupied_threshold < self.free_threshold:
            raise ValueError("occupied_threshold must be >= free_threshold")
        for name in ("confirmation_frames", "unknown_confirmation_frames"):
            value = getattr(self, name)
            if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
                raise ValueError(f"{name} must be a positive integer")


@dataclass(frozen=True, slots=True)
class OccupancyState:
    """Validated occupancy state for one parking-space ID."""

    roi_id: str
    status: OccupancyStatus
    confidence: float
    evidence: str

    def to_dict(self) -> dict[str, str | float]:
        return {
            "roi_id": self.roi_id,
            "status": self.status.value,
            "confidence": self.confidence,
            "evidence": self.evidence,
        }


@dataclass(frozen=True, slots=True)
class OccupancySnapshot:
    """One complete validated occupancy result."""

    camera_id: str
    timestamp: datetime
    states: dict[str, OccupancyState]
    occupied_count: int
    known_count: int
    unknown_count: int
    occupancy_ratio: float | None

    def to_dict(self) -> dict[str, object]:
        return {
            "camera_id": self.camera_id,
            "timestamp": self.timestamp.isoformat(),
            "states": {
                roi_id: state.to_dict() for roi_id, state in self.states.items()
            },
            "occupied_count": self.occupied_count,
            "known_count": self.known_count,
            "unknown_count": self.unknown_count,
            "occupancy_ratio": self.occupancy_ratio,
        }


@dataclass(slots=True)
class _TemporalState:
    confirmed: OccupancyStatus
    pending: OccupancyStatus
    pending_frames: int = 0


class OccupancyEngine:
    """Compute and stabilize parking occupancy for a fixed ROI set."""

    def __init__(self, roi_set: RoiSet, policy: OccupancyPolicy | None = None) -> None:
        self.roi_set = roi_set
        self.policy = policy or OccupancyPolicy()
        self._temporal: dict[str, _TemporalState] = {}

    def evaluate(
        self,
        detections: Sequence[Detection],
        *,
        predictions: Mapping[str, OccupancyPrediction] | None = None,
        iou_scores: Mapping[str, float] | None = None,
        timestamp: datetime | None = None,
        capture_available: bool = True,
    ) -> OccupancySnapshot:
        """Return one occupancy snapshot after temporal validation."""

        if timestamp is None:
            timestamp = datetime.now(UTC)
        predictions = predictions or {}
        if iou_scores is not None:
            if detections or predictions or not capture_available:
                raise ValueError("IoU scores require an exclusive, valid capture")
            if iou_scores.keys() != {roi.id for roi in self.roi_set.rois} or any(
                not 0 <= score <= 1 for score in iou_scores.values()
            ):
                raise ValueError("Expected one valid IoU per ROI")

        states: dict[str, OccupancyState] = {}
        for roi in self.roi_set.rois:
            if not capture_available:
                candidate = (
                    OccupancyStatus.UNKNOWN,
                    0.0,
                    "capture-unavailable",
                )
            elif iou_scores is not None:
                score = iou_scores[roi.id]
                raw = (
                    OccupancyStatus.OCCUPIED
                    if score >= self.policy.overlap_threshold
                    else OccupancyStatus.FREE
                )
                candidate = (raw, score, "max-iou")
            else:
                candidate = self._candidate_for(roi, detections, predictions)

            status = self._validate_temporally(roi.id, candidate[0])
            states[roi.id] = OccupancyState(
                roi_id=roi.id,
                status=status,
                confidence=candidate[1],
                evidence=candidate[2],
            )

        occupied_count = sum(
            state.status is OccupancyStatus.OCCUPIED for state in states.values()
        )
        unknown_count = sum(
            state.status is OccupancyStatus.UNKNOWN for state in states.values()
        )
        known_count = len(states) - unknown_count
        occupancy_ratio = occupied_count / known_count if known_count > 0 else None

        return OccupancySnapshot(
            camera_id=self.roi_set.camera_id,
            timestamp=timestamp,
            states=states,
            occupied_count=occupied_count,
            known_count=known_count,
            unknown_count=unknown_count,
            occupancy_ratio=occupancy_ratio,
        )

    def _candidate_for(
        self,
        roi: Roi,
        detections: Sequence[Detection],
        predictions: Mapping[str, OccupancyPrediction],
    ) -> tuple[OccupancyStatus, float, str]:
        best_overlap = 0.0
        best_detection_score = 0.0
        for detection in detections:
            overlap = box_roi_overlap(detection, roi, self.roi_set.resolution)
            if detection.mask is not None:
                mask_overlap = mask_roi_overlap(
                    detection.mask,
                    roi,
                    self.roi_set.resolution,
                )
                overlap = max(overlap, mask_overlap)
            if overlap > best_overlap:
                best_overlap = overlap
                best_detection_score = detection.score

        prediction = predictions.get(roi.id)
        if best_overlap >= self.policy.overlap_threshold:
            return (
                OccupancyStatus.OCCUPIED,
                best_detection_score,
                "vehicle-overlap",
            )

        if prediction is not None:
            free_probability = prediction.probabilities[0]
            occupied_probability = prediction.probabilities[1]
            if (
                prediction.label == "OCCUPIED"
                and occupied_probability >= self.policy.occupied_threshold
            ):
                return (
                    OccupancyStatus.OCCUPIED,
                    occupied_probability,
                    "resnet18",
                )
            if (
                prediction.label == "FREE"
                and free_probability >= self.policy.free_threshold
            ):
                return (
                    OccupancyStatus.FREE,
                    free_probability,
                    "resnet18",
                )
            return (
                OccupancyStatus.UNKNOWN,
                prediction.confidence,
                "low-classification-confidence",
            )

        return OccupancyStatus.FREE, 1.0, "no-vehicle"

    def _validate_temporally(
        self,
        roi_id: str,
        candidate: OccupancyStatus,
    ) -> OccupancyStatus:
        state = self._temporal.get(roi_id)
        if state is None:
            self._temporal[roi_id] = _TemporalState(
                confirmed=candidate,
                pending=candidate,
            )
            return candidate

        if candidate == state.confirmed:
            state.pending = candidate
            state.pending_frames = 0
            return state.confirmed

        if candidate == state.pending:
            state.pending_frames += 1
        else:
            state.pending = candidate
            state.pending_frames = 1

        required = (
            self.policy.unknown_confirmation_frames
            if candidate is OccupancyStatus.UNKNOWN
            else self.policy.confirmation_frames
        )
        if state.pending_frames >= required:
            state.confirmed = candidate
            state.pending = candidate
            state.pending_frames = 0

        return state.confirmed


def box_roi_overlap(
    detection: Detection,
    roi: Roi,
    resolution: Resolution,
) -> float:
    """Return intersection area divided by detection box area."""

    width = resolution.width
    height = resolution.height
    if width <= 0 or height <= 0:
        raise ValueError("resolution must be positive")

    x1, y1, x2, y2 = detection.box
    detection_box = shapely_box(x1, y1, x2, y2)
    roi_polygon = Polygon(roi.points)
    box_area = detection_box.area
    if box_area <= 0:
        return 0.0
    return float(detection_box.intersection(roi_polygon).area / box_area)


def mask_roi_overlap(
    mask: np.ndarray,
    roi: Roi,
    resolution: Resolution,
) -> float:
    """Return the fraction of mask pixels inside an ROI."""

    height, width = mask.shape

    if (width, height) != (
        resolution.width,
        resolution.height,
    ):
        raise ValueError("detection mask resolution does not match the ROI resolution")

    total_pixels = np.count_nonzero(mask)

    if total_pixels == 0:
        return 0.0

    roi_polygon = Polygon(roi.points)

    min_x, min_y, max_x, max_y = roi_polygon.bounds

    # Limit the search to the ROI bounding rectangle
    x0 = max(0, int(np.ceil(min_x)))
    y0 = max(0, int(np.ceil(min_y)))
    x1 = min(width - 1, int(np.floor(max_x)))
    y1 = min(height - 1, int(np.floor(max_y)))

    if x0 > x1 or y0 > y1:
        return 0.0

    # Extract only potentially intersecting pixels
    cropped_mask = mask[y0 : y1 + 1, x0 : x1 + 1]

    ys, xs = np.nonzero(cropped_mask)

    if len(xs) == 0:
        return 0.0

    # Vectorized geometric intersection
    points = shapely.points(
        xs + x0,
        ys + y0,
    )

    inside = shapely.covers(roi_polygon, points)

    return float(np.count_nonzero(inside) / total_pixels)
