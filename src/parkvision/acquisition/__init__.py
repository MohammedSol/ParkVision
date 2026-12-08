"""Common OpenCV acquisition sources and frame contract."""

from .errors import AcquisitionError, SourceUnavailableError
from .models import Frame
from .sources import (
    FrameSource,
    ImageSource,
    IPWebcamSource,
    IpWebcamSource,
    VideoFileSource,
    create_source,
)

__all__ = [
    "AcquisitionError",
    "Frame",
    "FrameSource",
    "IPWebcamSource",
    "ImageSource",
    "IpWebcamSource",
    "SourceUnavailableError",
    "VideoFileSource",
    "create_source",
]
