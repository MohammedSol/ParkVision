from typing import Annotated, Literal

from pydantic import BaseModel, Field

from parkvision_api.schemas.image_analysis import Diagnostics

ConfirmationFrames = Annotated[int, Field(strict=True, ge=1, le=3)]
Mode = Literal["Instant detection", "Balanced", "Stable"]
Identifier = Annotated[str, Field(pattern="^[a-f0-9]{32}$")]
Rate = Literal["0.5", "1", "2", "all"]
State = Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED", "CANCELLED"]


class Preview(BaseModel):
    upload_id: Identifier
    width: int
    height: int
    duration: float
    fps: float
    frames: int
    first_frame: str


class VideoRequest(BaseModel):
    upload_id: Identifier
    rois: str = Field(max_length=500000, description="ROI document as JSON text")
    sampling: Rate = "1"
    confirmation_frames: ConfirmationFrames = 3


class VideoDiagnostics(Diagnostics):
    stabilization_mode: Mode
    confirmation_frames: ConfirmationFrames


class Status(BaseModel):
    job_id: Identifier
    state: State
    processed: int
    total: int | None
    elapsed: float
    remaining: float | None
    error: str | None


class Observation(BaseModel):
    frame: int
    time: float
    occupied: int
    free: int
    unknown: int
    ratio: float | None
    vehicles: int
    inference_ms: float


class VideoResults(BaseModel):
    camera_id: str
    total_spaces: int
    sampling: Rate
    stabilization_mode: Mode
    confirmation_frames: ConfirmationFrames
    duration: float
    source_fps: float
    source_frames: int
    observations: list[Observation]
    mean_ratio: float | None
    min_ratio: float | None
    max_ratio: float | None
    mean_inference_ms: float
    processing_seconds: float
