"""Isolated provider tests with no weights, Torch, network or camera."""

from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from parkvision.acquisition import Frame, FrameSource
from parkvision.acquisition import SourceUnavailableError as CaptureError
from parkvision.common import Detection
from parkvision.contracts.occupancy import OccupancySnapshot, OccupancyStatus
from parkvision.inference import yolo
from parkvision.inference.contracts import PredictionProvider, SourceUnavailableError
from parkvision.occupancy import OccupancyEngine, OccupancyPolicy
from parkvision.roi import Resolution, Roi, RoiSet

NOW = datetime.now(UTC)
LAYOUT = RoiSet(
    "cam", Resolution(32, 32), (Roi("a", ((0, 0), (10, 0), (10, 10), (0, 10))),)
)
FRAME = Frame(np.zeros((32, 32, 3), dtype=np.uint8), NOW, "cam", 0)
CAR = Detection((0, 0, 10, 10), 2, "car", 0.8)


class Source(FrameSource):
    def __init__(self, items):
        self.items = items
        self.close = Mock()

    def frames(self):
        for item in self.items:
            if isinstance(item, Exception):
                raise item
            yield item


@pytest.fixture
def loader(monkeypatch):
    factory = Mock()
    factory.return_value.detect.return_value = ()
    monkeypatch.setattr(yolo, "_load_detector", factory)
    return factory


def read(provider: PredictionProvider):
    return provider.predict("cam", ("a",), NOW)


def test_single_load_max_iou_and_temporal_confirmation(loader):
    source = Source([FRAME] * 4)
    provider = yolo.YOLOv8sProvider(source, LAYOUT)
    # A box containing the entire ROI covers it fully but has low IoU.
    wide = Detection((0, 0, 30, 30), 2, "car", 0.99)
    loader.return_value.detect.side_effect = [(wide,), *((wide, CAR),) * 3]
    snaps = [read(provider) for _ in range(4)]
    assert all(isinstance(s, OccupancySnapshot) and s.timestamp == NOW for s in snaps)
    assert [s.occupied_count for s in snaps] == [0, 0, 0, 1]
    assert snaps[0].states["a"].confidence == pytest.approx(1 / 9)
    assert snaps[1].states["a"].confidence == 1
    loader.assert_called_once()
    provider.close()
    provider.close()
    source.close.assert_called_once()
    loader.return_value.close.assert_called_once()
    with pytest.raises(SourceUnavailableError):
        read(provider)


@pytest.mark.parametrize(
    "items",
    [
        [],
        [CaptureError("offline")],
        [None],
        [Frame(FRAME.image, NOW, "other", 0)],
        [Frame(FRAME.image[:0], NOW, "cam", 0)],
        [Frame(FRAME.image[:10], NOW, "cam", 0)],
        [ValueError("decode")],
    ],
)
def test_unusable_capture_never_becomes_free(loader, items):
    provider = yolo.YOLOv8sProvider(Source(items), LAYOUT)
    with pytest.raises(SourceUnavailableError):
        read(provider)
    loader.return_value.detect.assert_not_called()


def test_unknown_until_reconfirmed_after_invalid_frame(loader):
    provider = yolo.YOLOv8sProvider(Source([FRAME, None, FRAME, FRAME, FRAME]), LAYOUT)
    assert read(provider).states["a"].status is OccupancyStatus.FREE
    with pytest.raises(SourceUnavailableError):
        read(provider)
    for _ in range(2):
        snap = read(provider)
        assert snap.unknown_count == 1 and snap.occupancy_ratio is None
    assert read(provider).occupancy_ratio == 0


def test_reject_mismatches_before_capture_and_propagate_model_failure(loader):
    provider = yolo.YOLOv8sProvider(Source([FRAME]), LAYOUT)
    for camera, ids, stamp in [
        ("other", ("a",), NOW),
        ("cam", ("b",), NOW),
        ("cam", ("a", "a"), NOW),
        ("cam", ("a",), NOW.replace(tzinfo=None)),
    ]:
        with pytest.raises(ValueError):
            provider.predict(camera, ids, stamp)
    loader.return_value.detect.return_value = None
    with pytest.raises(RuntimeError, match="Missing detector"):
        read(provider)


def test_threshold_boundary_and_incomplete_scores():
    t = 0.3028182733514817
    engine = OccupancyEngine(
        LAYOUT, OccupancyPolicy(overlap_threshold=t, confirmation_frames=1)
    )
    for bad in [{}, {"a": float("nan")}, {"a": 2}]:
        with pytest.raises(ValueError):
            engine.evaluate((), iou_scores=bad)
    assert engine.evaluate((), iou_scores={"a": t}).occupied_count == 1
    assert engine.evaluate((), iou_scores={"a": t - 1e-12}).occupied_count == 0


def test_refuse_profile_drift(loader, tmp_path):
    config = tmp_path / "models.yaml"
    config.write_text(Path("configs/models.yaml").read_text().replace("1280", "640"))
    with pytest.raises(ValueError, match="Sprint 6"):
        yolo.YOLOv8sProvider(Source([]), LAYOUT, config=config)
    loader.assert_not_called()


def test_refuse_wrong_checkpoint_before_loading(monkeypatch, tmp_path):
    monkeypatch.setattr(yolo, "version", lambda name: "8.4.228")
    path = tmp_path / "yolov8s.pt"
    path.write_bytes(b"wrong")
    with pytest.raises(ValueError, match="checksum"):
        yolo._load_detector(path, {"ultralytics_version": "8.4.228", "sha256": "bad"})


def test_capture_timestamp_and_image_pairing(loader):
    from datetime import timedelta

    provider = yolo.YOLOv8sProvider(Source([FRAME, FRAME]), LAYOUT)
    first = provider.predict("cam", ("a",), NOW + timedelta(seconds=9))
    assert first.timestamp == FRAME.timestamp
    read(provider)
    with pytest.raises(ValueError, match="retained"):
        provider.render(first, 1)


def test_annotation_colors_and_no_mutation(monkeypatch):
    from parkvision.contracts.occupancy import OccupancyState
    from parkvision.inference import real_frame

    draw = Mock(wraps=real_frame.draw_rois)
    monkeypatch.setattr(real_frame, "draw_rois", draw)
    for status, expected in [
        ("FREE", (40, 220, 40)),
        ("OCCUPIED", (0, 130, 255)),
        ("UNKNOWN", (0, 255, 255)),
    ]:
        snap = OccupancySnapshot(
            "cam", NOW, {"a": OccupancyState("a", status, 0, "test")}
        )
        assert real_frame.render_real(FRAME, LAYOUT, snap, 1).startswith(
            bytes([255, 216])
        )
        assert draw.call_args.kwargs["color"] == expected
    assert not FRAME.image.any()


def test_video_loop_resets_temporal_state(loader, monkeypatch):
    from parkvision.acquisition import VideoFileSource

    source = VideoFileSource("demo.avi", "cam")

    monkeypatch.setattr(
        source,
        "frames",
        lambda: iter([FRAME, FRAME]),
    )

    provider = yolo.YOLOv8sProvider(
        source,
        LAYOUT,
        loop=True,
    )

    loader.return_value.detect.side_effect = [
        (CAR,),
        (CAR,),
        (),
        (),
    ]

    try:
        snapshots = [read(provider) for _ in range(4)]

        assert [s.occupied_count for s in snapshots] == [1, 1, 0, 0]

        loader.assert_called_once()
    finally:
        provider.close()


def test_video_stops_without_loop(loader, monkeypatch):
    from parkvision.acquisition import VideoFileSource
    from parkvision.inference.contracts import EndOfRecording

    source = VideoFileSource("demo.avi", "cam")

    monkeypatch.setattr(
        source,
        "frames",
        lambda: iter([FRAME]),
    )

    provider = yolo.YOLOv8sProvider(source, LAYOUT)

    try:
        read(provider)

        with pytest.raises(EndOfRecording):
            read(provider)
    finally:
        provider.close()


def test_loop_rejects_non_video_source(loader):
    with pytest.raises(ValueError, match="local video"):
        yolo.YOLOv8sProvider(
            Source([FRAME]),
            LAYOUT,
            loop=True,
        )

    loader.assert_not_called()


def test_loop_rejects_empty_recording(loader, monkeypatch):
    from parkvision.acquisition import VideoFileSource

    source = VideoFileSource("demo.avi", "cam")

    monkeypatch.setattr(
        source,
        "frames",
        lambda: iter([]),
    )

    provider = yolo.YOLOv8sProvider(
        source,
        LAYOUT,
        loop=True,
    )

    try:
        with pytest.raises(SourceUnavailableError):
            read(provider)

        loader.return_value.detect.assert_not_called()
    finally:
        provider.close()
