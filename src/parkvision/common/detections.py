"""Common detection contract and normalization helpers."""

from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from typing import Any

import cv2
import numpy as np

YOLO_NAMES = {1: "bicycle", 2: "car", 3: "motorcycle", 5: "bus", 7: "truck"}
TORCHVISION_NAMES = {
    2: "bicycle",
    3: "car",
    4: "motorcycle",
    6: "bus",
    8: "truck",
}
COCO_CLASS_NAMES = TORCHVISION_NAMES
VEHICLE_CLASS_IDS = frozenset(TORCHVISION_NAMES)
YOLO_VEHICLE_IDS = frozenset(YOLO_NAMES)


@dataclass(frozen=True, slots=True)
class Detection:
    """One vehicle detection in ``(x1, y1, x2, y2)`` image coordinates."""

    box: tuple[float, float, float, float]
    class_id: int
    label: str
    score: float
    mask: np.ndarray | None = None

    def __post_init__(self) -> None:
        if len(self.box) != 4 or not all(isfinite(value) for value in self.box):
            raise ValueError("detection box must contain four finite values")
        x1, y1, x2, y2 = self.box
        if x2 <= x1 or y2 <= y1:
            raise ValueError("detection box must have positive area")
        if not isinstance(self.class_id, int) or isinstance(self.class_id, bool):
            raise ValueError("class_id must be an integer")
        if not self.label:
            raise ValueError("detection label must not be empty")
        if not 0 <= self.score <= 1 or not isfinite(self.score):
            raise ValueError("detection score must be between zero and one")
        if self.mask is not None:
            if not isinstance(self.mask, np.ndarray) or self.mask.ndim != 2:
                raise ValueError("detection mask must be a two-dimensional NumPy array")
            if self.mask.dtype != np.bool_:
                raise ValueError("detection mask must be boolean")


def normalize_detections(
    boxes: Any,
    scores: Any,
    class_ids: Any,
    *,
    masks: Any = None,
    threshold: float = 0.25,
    frame_shape: tuple[int, int] | None = None,
    labels: Mapping[int, str] | list[str] | None = None,
    allowed_class_ids: frozenset[int] = VEHICLE_CLASS_IDS,
    mask_threshold: float = 0.5,
) -> tuple[Detection, ...]:
    """Normalize model tensors into the shared vehicle detection contract."""

    if not 0 <= threshold <= 1:
        raise ValueError("threshold must be between zero and one")
    if not 0 <= mask_threshold <= 1:
        raise ValueError("mask_threshold must be between zero and one")
    boxes_array = _to_numpy(boxes).reshape((-1, 4))
    scores_array = _to_numpy(scores).reshape(-1)
    class_array = _to_numpy(class_ids).reshape(-1)
    if not len(boxes_array) == len(scores_array) == len(class_array):
        raise ValueError("boxes, scores and class_ids must have the same length")

    masks_array = None if masks is None else _normalize_masks(masks)
    if masks_array is not None and len(masks_array) != len(boxes_array):
        raise ValueError("masks must have one entry per box")

    height, width = frame_shape if frame_shape is not None else (None, None)
    normalized: list[Detection] = []
    for index, (box, score_value, class_value) in enumerate(
        zip(boxes_array, scores_array, class_array, strict=True)
    ):
        score = float(score_value)
        class_id = int(class_value)
        if score < threshold or class_id not in allowed_class_ids:
            continue
        x1, y1, x2, y2 = map(float, box)
        if width is not None and height is not None:
            x1, x2 = sorted((max(0.0, min(x1, width)), max(0.0, min(x2, width))))
            y1, y2 = sorted((max(0.0, min(y1, height)), max(0.0, min(y2, height))))
        if x2 <= x1 or y2 <= y1:
            continue
        mask = None
        if masks_array is not None:
            mask = masks_array[index].astype(np.float32) >= mask_threshold
        normalized.append(
            Detection(
                box=(x1, y1, x2, y2),
                class_id=class_id,
                label=_label_for(class_id, labels),
                score=score,
                mask=mask,
            )
        )
    return tuple(normalized)


def draw_detections(
    image: np.ndarray,
    detections: tuple[Detection, ...],
    *,
    color: tuple[int, int, int] = (0, 255, 255),
) -> np.ndarray:
    """Return a BGR copy with detection boxes, labels and optional masks."""

    if image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 3:
        raise ValueError("image must be a uint8 BGR array with three channels")
    output = image.copy()
    for detection in detections:
        if detection.mask is not None:
            if detection.mask.shape != output.shape[:2]:
                raise ValueError("detection mask resolution does not match image")
            output[detection.mask] = (
                0.7 * output[detection.mask] + 0.3 * np.asarray(color)
            ).astype(np.uint8)
        x1, y1, x2, y2 = map(int, detection.box)
        cv2.rectangle(output, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            output,
            f"{detection.label} {detection.score:.2f}",
            (x1, max(0, y1 - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            1,
            cv2.LINE_AA,
        )
    return output


def _normalize_masks(masks: Any) -> np.ndarray:
    array = _to_numpy(masks)
    if array.ndim == 4 and array.shape[1] == 1:
        array = array[:, 0]
    if array.ndim != 3:
        raise ValueError("masks must have shape (count, height, width)")
    return array


def _to_numpy(value: Any) -> np.ndarray:
    if hasattr(value, "detach"):
        value = value.detach().cpu().numpy()
    return np.asarray(value)


def _label_for(class_id: int, labels: Mapping[int, str] | list[str] | None) -> str:
    if labels is None:
        return COCO_CLASS_NAMES.get(class_id, f"class-{class_id}")
    if isinstance(labels, list):
        return labels[class_id] if class_id < len(labels) else f"class-{class_id}"
    return labels.get(class_id, f"class-{class_id}")
