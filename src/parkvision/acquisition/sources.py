"""OpenCV-backed image, video-file and IP Webcam sources."""

from collections.abc import Callable, Iterator
from pathlib import Path
from time import sleep
from typing import Any
from urllib.parse import urlparse

import cv2
import numpy as np

from .errors import SourceUnavailableError
from .models import Frame, utc_now

CaptureFactory = Callable[[str | int], Any]
Clock = Callable[[], Any]


class FrameSource:
    """Interface shared by every image or video source."""

    def frames(self) -> Iterator[Frame]:
        """Yield decoded frames in source order."""

        raise NotImplementedError

    def close(self) -> None:
        """Release source resources; safe to call more than once."""

    def __iter__(self) -> Iterator[Frame]:
        return self.frames()

    def __enter__(self) -> "FrameSource":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class ImageSource(FrameSource):
    """Read one local image and expose it as one BGR frame."""

    def __init__(self, path: str | Path, source_id: str | None = None) -> None:
        self.path = Path(path)
        self.source_id = source_id or self.path.name

    def frames(self) -> Iterator[Frame]:
        image = cv2.imread(str(self.path), cv2.IMREAD_COLOR)
        if image is None:
            raise SourceUnavailableError(f"Unable to read image source: {self.path}")
        yield Frame(
            image=image,
            timestamp=utc_now(),
            source_id=self.source_id,
            index=0,
            metadata={
                "source_type": "image",
                "color_order": "BGR",
                "height": image.shape[0],
                "width": image.shape[1],
            },
        )


class _VideoCaptureSource(FrameSource):
    """Shared capture lifecycle and frame conversion for OpenCV streams."""

    def __init__(
        self,
        source: str | Path,
        source_id: str | None = None,
        *,
        capture_factory: CaptureFactory = cv2.VideoCapture,
        clock: Clock = utc_now,
    ) -> None:
        self.source = str(source)
        self.source_id = source_id or self.source
        self._capture_factory = capture_factory
        self._clock = clock
        self._capture: Any | None = None

    def _open(self) -> Any:
        self._release()
        capture = self._capture_factory(self.source)
        if not capture.isOpened():
            capture.release()
            raise SourceUnavailableError(f"Unable to open source: {self.source}")
        self._capture = capture
        return capture

    def _release(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    def close(self) -> None:
        self._release()

    def _frame(self, image: np.ndarray, index: int, source_type: str) -> Frame:
        if not isinstance(image, np.ndarray) or image.ndim != 3 or not image.size:
            raise SourceUnavailableError("Invalid decoded image")
        return Frame(
            image=image,
            timestamp=self._clock(),
            source_id=self.source_id,
            index=index,
            metadata={
                "source_type": source_type,
                "color_order": "BGR",
                "height": image.shape[0],
                "width": image.shape[1],
            },
        )


class VideoFileSource(_VideoCaptureSource):
    """Read a local video file until OpenCV reports end-of-file."""

    def frames(self) -> Iterator[Frame]:
        capture = self._open()
        index = 0
        try:
            while True:
                ok, image = capture.read()
                if not ok:
                    return
                yield self._frame(image, index, "video")
                index += 1
        finally:
            self._release()


class IpWebcamSource(_VideoCaptureSource):
    """Read an IP Webcam URL with bounded reconnect attempts.

    ``max_reconnect_attempts`` counts retries after the initial connection.
    A value of zero therefore fails on the first unavailable connection or
    interrupted read.
    """

    def __init__(
        self,
        url: str,
        source_id: str | None = None,
        *,
        max_reconnect_attempts: int = 3,
        reconnect_delay: float = 1.0,
        capture_factory: CaptureFactory = cv2.VideoCapture,
        clock: Clock = utc_now,
        sleep_fn: Callable[[float], None] = sleep,
    ) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https", "rtsp"} or not parsed.netloc:
            raise ValueError("IP Webcam source must be an http, https or rtsp URL")
        if max_reconnect_attempts < 0:
            raise ValueError("max_reconnect_attempts must be non-negative")
        if reconnect_delay < 0:
            raise ValueError("reconnect_delay must be non-negative")
        super().__init__(
            url,
            source_id,
            capture_factory=capture_factory,
            clock=clock,
        )
        self.max_reconnect_attempts = max_reconnect_attempts
        self.reconnect_delay = reconnect_delay
        self._sleep = sleep_fn

    def frames(self) -> Iterator[Frame]:
        index = 0
        reconnects = 0
        try:
            while True:
                if self._capture is None:
                    try:
                        capture = self._open()
                    except SourceUnavailableError:
                        if reconnects >= self.max_reconnect_attempts:
                            raise
                        reconnects += 1
                        self._sleep(self.reconnect_delay)
                        continue
                else:
                    capture = self._capture

                ok, image = capture.read()
                if ok:
                    reconnects = 0
                    yield self._frame(image, index, "ip_webcam")
                    index += 1
                    continue

                self._release()
                if reconnects >= self.max_reconnect_attempts:
                    raise SourceUnavailableError(
                        f"IP Webcam stream interrupted: {self.source}"
                    )
                reconnects += 1
                self._sleep(self.reconnect_delay)
        finally:
            self._release()


# Keep both spellings discoverable for callers and documentation.
IPWebcamSource = IpWebcamSource


def create_source(
    source: str | Path,
    *,
    kind: str = "auto",
    source_id: str | None = None,
    max_reconnect_attempts: int = 3,
    reconnect_delay: float = 1.0,
) -> FrameSource:
    """Build an acquisition source from a path or network URL."""

    value = str(source)
    if kind == "image":
        return ImageSource(value, source_id)
    if kind == "video":
        return VideoFileSource(value, source_id)
    if kind in {"ip", "webcam", "ip_webcam"}:
        return IpWebcamSource(
            value,
            source_id,
            max_reconnect_attempts=max_reconnect_attempts,
            reconnect_delay=reconnect_delay,
        )
    if kind != "auto":
        raise ValueError(f"Unknown source kind: {kind}")

    parsed = urlparse(value)
    if parsed.scheme in {"http", "https", "rtsp"} and parsed.netloc:
        return IpWebcamSource(
            value,
            source_id,
            max_reconnect_attempts=max_reconnect_attempts,
            reconnect_delay=reconnect_delay,
        )
    if Path(value).suffix.lower() in {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff"}:
        return ImageSource(value, source_id)
    return VideoFileSource(value, source_id)
