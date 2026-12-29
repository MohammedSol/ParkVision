from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from parkvision.inference import image_analysis as ia
from parkvision.roi import RoiSet

DOC = {
    "camera_id": "test",
    "resolution": {"width": 80, "height": 60},
    "rois": [{"id": "A01", "points": [[10, 10], [50, 10], [50, 40], [10, 40]]}],
}


@pytest.fixture
def analyzer(monkeypatch):
    detector = Mock()
    monkeypatch.setattr(ia, "_load_detector", lambda *_: detector)
    return ia.ImageAnalyzer(), detector


def test_independent(analyzer):
    engine, detector = analyzer
    detector.detect.side_effect = [
        [Mock(label="car", score=0.9, box=(10, 10, 50, 40))],
        [],
    ]
    image = cv2.imencode(".jpg", np.zeros((60, 80, 3), dtype=np.uint8))[1].tobytes()
    rois = RoiSet.from_dict(DOC)
    first = engine.analyze(image, rois)
    assert first.snapshot.occupied_count == 1
    assert first.snapshot.states["A01"].confidence == 1
    assert engine.analyze(image, rois).free_count == 1
    engine.close()
    engine.close()
    detector.close.assert_called_once()
    with pytest.raises(RuntimeError):
        engine.analyze(image, rois)


@pytest.mark.parametrize(
    "image,doc",
    [
        (b"", DOC),
        (b"invalid", DOC),
        (b"bad", {**DOC, "rois": []}),
        (cv2.imencode(".png", np.zeros((10, 10, 3), dtype=np.uint8))[1].tobytes(), DOC),
    ],
)
def test_invalid(analyzer, image, doc):
    engine, detector = analyzer
    with pytest.raises(ValueError):
        engine.analyze(image, RoiSet.from_dict(doc))
    detector.detect.assert_not_called()


def test_original_boxes_and_best_iou(analyzer):
    from datetime import UTC, datetime

    from parkvision.acquisition import Frame
    from parkvision.common import Detection

    engine, detector = analyzer
    detector.detect.return_value = [
        Detection((10, 10, 20, 40), 2, "car", 0.98),
        Detection((10, 10, 30, 40), 7, "truck", 0.34),
        Detection((10, 10, 30, 40), 2, "car", 0.9),
    ]
    image = np.zeros((60, 80, 3), dtype=np.uint8)
    rois = RoiSet.from_dict(DOC)
    details = engine.analyze(cv2.imencode(".png", image)[1].tobytes(), rois).diagnostics
    assert details["vehicles"][1]["box"] == [10, 10, 30, 40]
    assert details["vehicles"][1]["confidence"] == 0.34
    region = details["regions"][0]
    assert region["max_iou"] == 0.5 and region["vehicle_id"] == 2
    assert region["raw"] == region["final"] == "OCCUPIED"
    assert details["confirmation_frames"] == 1
    frame = Frame(image, datetime.now(UTC), "test", 0)
    _, video = engine.observe(frame, rois, engine.video_engine(rois))
    assert details["regions"] == video["regions"]
    assert details["vehicles"] == video["vehicles"]


def test_no_match_when_touching(analyzer):
    engine, detector = analyzer
    detector.detect.return_value = [Mock(box=(50, 10, 60, 30), label="car", score=0.7)]
    data = cv2.imencode(".png", np.zeros((60, 80, 3), dtype=np.uint8))[1].tobytes()
    details = engine.analyze(data, RoiSet.from_dict(DOC)).diagnostics
    assert details["regions"][0]["vehicle_id"] is None
    assert details["regions"][0]["max_iou"] == 0
