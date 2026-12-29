import numpy as np

from parkvision.acquisition import Frame
from parkvision.acquisition.models import utc_now
from parkvision.models import FasterRCNNDetector, MaskRCNNDetector, YOLODetector


class FakeBoxes:
    xyxy = np.array([[2, 2, 18, 18], [1, 1, 5, 5]])
    conf = np.array([0.9, 0.1])
    cls = np.array([2, 7])


class FakeYoloResult:
    boxes = FakeBoxes()
    masks = None
    names = {2: "car", 7: "truck"}


class FakeYoloModel:
    def __init__(self):
        self.closed = False

    def predict(self, **_kwargs):
        return [FakeYoloResult()]

    def close(self):
        self.closed = True


class FakeTorchvisionModel:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


def frame():
    return Frame(np.zeros((20, 30, 3), dtype=np.uint8), utc_now(), "test", 0)


def torchvision_output(with_mask=False):
    output = {
        "boxes": np.array([[2, 2, 18, 18], [1, 1, 4, 4]]),
        "scores": np.array([0.9, 0.1]),
        "labels": np.array([3, 8]),
    }
    if with_mask:
        output["masks"] = np.array(
            [[[0.8] * 30] * 20, [[0.1] * 30] * 20],
            dtype=np.float32,
        )
    return output


def test_yolo_adapter_normalizes_output_and_releases_model():
    model = FakeYoloModel()
    detector = YOLODetector(model=model)

    detections = detector.detect(frame())
    detector.close()

    assert len(detections) == 1
    assert detections[0].label == "car"
    assert model.closed


def test_faster_rcnn_adapter_uses_common_contract():
    model = FakeTorchvisionModel()
    detector = FasterRCNNDetector(
        model=model,
        inference=lambda _image: torchvision_output(),
    )

    detections = detector.detect(frame())
    detector.close()

    assert len(detections) == 1
    assert detections[0].label == "car"
    assert model.closed


def test_mask_rcnn_adapter_converts_masks():
    detector = MaskRCNNDetector(
        model=FakeTorchvisionModel(),
        inference=lambda _image: torchvision_output(with_mask=True),
    )

    detections = detector.detect(frame())

    assert detections[0].mask.shape == (20, 30)
    assert detections[0].mask.all()
    detector.close()


def test_three_adapters_can_be_loaded_and_released_successively():
    yolo_model = FakeYoloModel()
    faster_model = FakeTorchvisionModel()
    mask_model = FakeTorchvisionModel()
    detectors = [
        YOLODetector(model=yolo_model),
        FasterRCNNDetector(
            model=faster_model,
            inference=lambda _image: torchvision_output(),
        ),
        MaskRCNNDetector(
            model=mask_model,
            inference=lambda _image: torchvision_output(with_mask=True),
        ),
    ]

    for detector in detectors:
        assert detector.detect(frame())
        detector.close()

    assert yolo_model.closed and faster_model.closed and mask_model.closed


def test_vehicle_names_and_filters(monkeypatch):
    boxes = np.tile([1, 1, 4, 4], (9, 1))
    ids = np.arange(9)
    scores = np.ones(9)
    monkeypatch.setattr(FakeBoxes, "xyxy", boxes)
    monkeypatch.setattr(FakeBoxes, "conf", scores)
    monkeypatch.setattr(FakeBoxes, "cls", ids)
    result = YOLODetector(model=FakeYoloModel()).detect(frame())
    assert {d.class_id: d.label for d in result} == {
        1: "bicycle",
        2: "car",
        3: "motorcycle",
        5: "bus",
        7: "truck",
    }
    for adapter in (FasterRCNNDetector, MaskRCNNDetector):
        model = adapter(
            model=FakeTorchvisionModel(),
            inference=lambda _: dict(boxes=boxes, labels=ids, scores=scores),
        )
        assert {d.class_id: d.label for d in model.detect(frame())} == {
            2: "bicycle",
            3: "car",
            4: "motorcycle",
            6: "bus",
            8: "truck",
        }
