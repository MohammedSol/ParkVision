"""Public camera configuration. Never serialize internal file names or URLs."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

from parkvision_api.schemas.video_analysis import ConfirmationFrames, Identifier

Kind = Literal["replay", "phone", "ip"]
CameraId = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,47}$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Probe(Input):
    kind: Kind
    upload_id: Identifier | None = None
    camera_url: SecretStr | None = None
    existing: CameraId | None = None


class Tested(BaseModel):
    ticket: Identifier
    width: int
    height: int
    first_frame: str


class CameraOptions(Input):
    name: str = Field(min_length=1, max_length=80, pattern=r"^[^\x00-\x1f\x7f]+$")
    interval: int = Field(ge=1, le=20)
    confirmation_frames: ConfirmationFrames
    loop: bool


class Save(CameraOptions):
    camera_id: CameraId
    ticket: Identifier
    rois: str = Field(max_length=500000)
    revision: Identifier | None = None


class Source(CameraOptions):
    camera_id: CameraId
    kind: Kind
    revision: Identifier
    width: int
    height: int


class Inventory(BaseModel):
    sources: list[Source]
    active: str | None
    phase: Literal["idle", "starting", "running", "stopping", "restarting"]
    busy: bool
    active_video_job: Identifier | None = None
    network_enabled: bool
