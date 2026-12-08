from datetime import UTC, datetime

import cv2
import numpy as np
import pytest

from parkvision.acquisition import (
    Frame,
    ImageSource,
    IpWebcamSource,
    SourceUnavailableError,
    VideoFileSource,
)


class FakeCapture:
    def __init__(self, frames=(), opened=True):
        self.frames = iter(frames)
        self.opened = opened
        self.released = 0

    def isOpened(self):
        return self.opened

    def read(self):
        try:
            return True, next(self.frames)
        except StopIteration:
            return False, None

    def release(self):
        self.released += 1


def image(value: int, shape=(8, 10, 3)):
    return np.full(shape, value, dtype=np.uint8)


def test_frame_contract_uses_bgr_and_utc():
    frame = Frame(image(1), datetime.now(UTC), "test", 0)

    assert frame.color_order == "BGR"
    assert (frame.width, frame.height) == (10, 8)


def test_image_source_reads_one_frame(tmp_path):
    path = tmp_path / "reference.png"
    expected = image(42)
    assert cv2.imwrite(str(path), expected)

    frames = list(ImageSource(path, source_id="sample"))

    assert len(frames) == 1
    assert frames[0].source_id == "sample"
    assert frames[0].index == 0
    assert frames[0].metadata["source_type"] == "image"
    np.testing.assert_array_equal(frames[0].image, expected)


def test_image_source_reports_missing_file(tmp_path):
    with pytest.raises(SourceUnavailableError):
        list(ImageSource(tmp_path / "missing.png"))


def test_video_file_preserves_order_and_ends(tmp_path):
    path = tmp_path / "ordered.mp4"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 8.0, (10, 8))
    if not writer.isOpened():
        writer.release()
        pytest.skip("OpenCV MP4 encoder is unavailable")
    for value in (0, 80, 160, 240):
        writer.write(image(value))
    writer.release()

    frames = list(VideoFileSource(path))

    assert [frame.index for frame in frames] == list(range(4))
    assert [round(float(frame.image.mean())) for frame in frames] == sorted(
        round(float(frame.image.mean())) for frame in frames
    )
    assert frames[-1].metadata["source_type"] == "video"


def test_video_source_releases_capture_when_closed():
    capture = FakeCapture([image(1), image(2)])
    source = VideoFileSource("sample.mp4", capture_factory=lambda _: capture)

    frames = source.frames()
    next(frames)
    source.close()

    assert capture.released == 1


def test_ip_webcam_reconnects_once_after_interruption():
    captures = [
        FakeCapture([image(1)]),
        FakeCapture([image(2)]),
        FakeCapture([], opened=False),
    ]

    def factory(_):
        return captures.pop(0)

    source = IpWebcamSource(
        "http://camera.test/video",
        max_reconnect_attempts=1,
        reconnect_delay=0,
        capture_factory=factory,
    )
    frames = source.frames()

    assert next(frames).image[0, 0, 0] == 1
    assert next(frames).image[0, 0, 0] == 2
    with pytest.raises(SourceUnavailableError):
        next(frames)
    assert all(capture.released == 1 for capture in captures)


def test_ip_webcam_limits_reconnect_attempts():
    captures = [FakeCapture([], opened=False) for _ in range(4)]
    source = IpWebcamSource(
        "http://camera.test/video",
        max_reconnect_attempts=2,
        reconnect_delay=0,
        capture_factory=lambda _: captures.pop(0),
    )

    with pytest.raises(SourceUnavailableError):
        next(source.frames())

    assert len(captures) == 1
