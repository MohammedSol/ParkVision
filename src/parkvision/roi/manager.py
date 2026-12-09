"""ROI definitions, validation, JSON persistence and image rendering."""

import json
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from shapely.geometry import Polygon
from shapely.validation import explain_validity

Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class Resolution:
    """Image resolution used to validate ROI coordinates."""

    width: int
    height: int

    def __post_init__(self) -> None:
        if (
            not isinstance(self.width, int)
            or not isinstance(self.height, int)
            or isinstance(self.width, bool)
            or isinstance(self.height, bool)
            or self.width <= 0
            or self.height <= 0
        ):
            raise ValueError("resolution width and height must be positive integers")


@dataclass(frozen=True, slots=True)
class Roi:
    """One named polygon in image pixel coordinates."""

    id: str
    points: tuple[Point, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValueError("ROI id must be non-empty text")
        points = _normalize_points(self.points)
        if len(points) < 3:
            raise ValueError("ROI must contain at least three points")
        if len(set(points)) != len(points):
            raise ValueError(f"ROI {self.id!r} contains duplicate points")
        polygon = Polygon(points)
        if not polygon.is_valid or polygon.area <= 0:
            reason = explain_validity(polygon)
            raise ValueError(f"ROI {self.id!r} is invalid: {reason}")
        object.__setattr__(self, "points", points)


@dataclass(frozen=True, slots=True)
class RoiSet:
    """Validated ROIs belonging to one camera and resolution."""

    camera_id: str
    resolution: Resolution
    rois: tuple[Roi, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.camera_id, str) or not self.camera_id.strip():
            raise ValueError("camera_id must be non-empty text")
        rois = tuple(self.rois)
        ids = [roi.id for roi in rois]
        if len(ids) != len(set(ids)):
            raise ValueError("ROI ids must be unique")
        for roi in rois:
            for x, y in roi.points:
                outside_x = not 0 <= x < self.resolution.width
                outside_y = not 0 <= y < self.resolution.height
                if outside_x or outside_y:
                    raise ValueError(
                        f"ROI {roi.id!r} point ({x}, {y}) is outside "
                        f"{self.resolution.width}x{self.resolution.height}"
                    )
        object.__setattr__(self, "rois", rois)

    def to_dict(self) -> dict[str, Any]:
        """Return the versioned JSON-compatible ROI contract."""

        return {
            "camera_id": self.camera_id,
            "resolution": {
                "width": self.resolution.width,
                "height": self.resolution.height,
            },
            "rois": [
                {"id": roi.id, "points": [[x, y] for x, y in roi.points]}
                for roi in self.rois
            ],
        }

    @classmethod
    def from_dict(cls, payload: Any) -> "RoiSet":
        """Validate and load the JSON contract from a decoded object."""

        if not isinstance(payload, dict):
            raise ValueError("ROI document must be a JSON object")
        try:
            camera_id = payload["camera_id"]
            raw_resolution = payload["resolution"]
            raw_rois = payload["rois"]
            width = raw_resolution["width"]
            height = raw_resolution["height"]
        except (KeyError, TypeError) as exc:
            raise ValueError("ROI document has an invalid header") from exc
        if (
            not isinstance(camera_id, str)
            or not isinstance(raw_resolution, dict)
            or not isinstance(width, int)
            or not isinstance(height, int)
            or not isinstance(raw_rois, list)
        ):
            raise ValueError("ROI document has an invalid header")
        resolution = Resolution(width, height)

        rois = []
        for raw_roi in raw_rois:
            if not isinstance(raw_roi, dict):
                raise ValueError("each ROI must be an object")
            try:
                rois.append(Roi(raw_roi["id"], tuple(raw_roi["points"])))
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError("ROI entry is invalid") from exc
        return cls(camera_id, resolution, tuple(rois))

    def save(self, path: str | Path) -> None:
        """Persist the validated contract as readable UTF-8 JSON."""

        Path(path).write_text(
            json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8"
        )

    @classmethod
    def load(cls, path: str | Path) -> "RoiSet":
        """Read, decode and validate a JSON ROI contract."""

        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))


class RoiManager:
    """Small mutable facade for editing and rendering a validated ROI set."""

    def __init__(
        self,
        camera_id: str,
        resolution: Resolution,
        rois: tuple[Roi, ...] = (),
    ) -> None:
        self._roi_set = RoiSet(camera_id, resolution, rois)

    @property
    def roi_set(self) -> RoiSet:
        return self._roi_set

    def add(self, roi: Roi) -> None:
        """Add one ROI, validating IDs and coordinates."""

        self._roi_set = RoiSet(
            self._roi_set.camera_id,
            self._roi_set.resolution,
            self._roi_set.rois + (roi,),
        )

    def remove(self, roi_id: str) -> None:
        """Remove an ROI by ID or raise when it does not exist."""

        remaining = tuple(roi for roi in self._roi_set.rois if roi.id != roi_id)
        if len(remaining) == len(self._roi_set.rois):
            raise KeyError(roi_id)
        self._roi_set = RoiSet(
            self._roi_set.camera_id,
            self._roi_set.resolution,
            remaining,
        )

    def save(self, path: str | Path) -> None:
        self._roi_set.save(path)

    @classmethod
    def load(cls, path: str | Path) -> "RoiManager":
        roi_set = RoiSet.load(path)
        return cls(roi_set.camera_id, roi_set.resolution, roi_set.rois)

    def draw(self, image: np.ndarray) -> np.ndarray:
        return draw_rois(image, self._roi_set)


def draw_rois(
    image: np.ndarray,
    roi_set: RoiSet,
    *,
    color: tuple[int, int, int] = (0, 255, 0),
    thickness: int = 2,
) -> np.ndarray:
    """Return a copy of ``image`` with ROI contours and IDs drawn in BGR."""

    if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("image must be a uint8 BGR array with three channels")
    height, width = image.shape[:2]
    if (width, height) != (roi_set.resolution.width, roi_set.resolution.height):
        raise ValueError("image resolution does not match the ROI resolution")
    if thickness <= 0:
        raise ValueError("thickness must be positive")

    annotated = image.copy()
    for roi in roi_set.rois:
        points = np.asarray(roi.points, dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(annotated, [points], True, color, thickness)
        x, y = points[0, 0]
        cv2.putText(
            annotated,
            roi.id,
            (int(x), max(0, int(y) - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            1,
            cv2.LINE_AA,
        )
    return annotated


def _normalize_points(points: Any) -> tuple[Point, ...]:
    if not isinstance(points, (list, tuple)):
        raise ValueError("ROI points must be a list")
    normalized = []
    for point in points:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise ValueError("each ROI point must contain x and y")
        try:
            x, y = float(point[0]), float(point[1])
        except (TypeError, ValueError) as exc:
            raise ValueError("ROI coordinates must be numbers") from exc
        if not isfinite(x) or not isfinite(y):
            raise ValueError("ROI coordinates must be finite")
        normalized.append((x, y))
    return tuple(normalized)
