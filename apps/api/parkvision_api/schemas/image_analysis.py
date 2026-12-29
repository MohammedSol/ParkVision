"""Response schemas for static parking image analysis."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ImageSpaceState(BaseModel):
    roi_id: str
    status: Literal["FREE", "OCCUPIED", "UNKNOWN"]
    confidence: float = Field(description="Maximum IoU, not a probability")
    evidence: str


class Vehicle(BaseModel):
    id: int
    box: tuple[float, float, float, float]
    label: str
    confidence: float


class Match(BaseModel):
    roi_id: str
    points: list[tuple[float, float]]
    max_iou: float
    vehicle_id: int | None
    raw: Literal["FREE", "OCCUPIED"]
    final: Literal["FREE", "OCCUPIED", "UNKNOWN"]


class Diagnostics(BaseModel):
    frame: int
    time: float | None = None
    width: int
    height: int
    confidence_threshold: float
    iou_threshold: float
    confirmation_frames: int
    inference_ms: float
    vehicles: list[Vehicle]
    regions: list[Match]
    preview: str | None = None


class ImageAnalysisResponse(BaseModel):
    camera_id: str
    timestamp: datetime

    total_count: int
    free_count: int
    occupied_count: int
    unknown_count: int
    known_count: int
    occupancy_ratio: float | None

    vehicle_count: int
    inference_ms: float
    processing_ms: float

    width: int
    height: int
    pipeline_version: str

    states: dict[str, ImageSpaceState]
    annotated_image: str
    diagnostics: Diagnostics
