"""Contracts shared by model adapters and downstream occupancy code."""

from .detections import (
    COCO_CLASS_NAMES,
    VEHICLE_CLASS_IDS,
    Detection,
    draw_detections,
    normalize_detections,
)

__all__ = [
    "COCO_CLASS_NAMES",
    "VEHICLE_CLASS_IDS",
    "Detection",
    "draw_detections",
    "normalize_detections",
]
