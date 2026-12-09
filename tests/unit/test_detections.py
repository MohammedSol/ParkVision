import cv2
import numpy as np
import pytest

from parkvision.common import Detection, draw_detections, normalize_detections


def test_normalization_filters_vehicles_and_thresholds_boxes():
    detections = normalize_detections(
        [[-10, 5, 100, 100], [1, 1, 20, 20], [2, 2, 30, 30], [10, 10, 40, 40]],
        [0.8, 0.2, 0.9, 0.7],
        [3, 3, 1, 8],
        threshold=0.5,
        frame_shape=(50, 80),
    )

    assert len(detections) == 2
    assert detections[0].label == "car"
    assert detections[0].box == (0.0, 5.0, 80.0, 50.0)
    assert detections[1].label == "truck"


def test_mask_conversion_is_boolean():
    detections = normalize_detections(
        [[1, 1, 4, 4]],
        [0.9],
        [3],
        masks=np.array([[[0.1, 0.8], [0.9, 0.2]]]),
    )

    assert detections[0].mask.dtype == np.bool_
    np.testing.assert_array_equal(detections[0].mask, [[False, True], [True, False]])


def test_normalization_rejects_mismatched_outputs():
    with pytest.raises(ValueError, match="same length"):
        normalize_detections([[1, 1, 2, 2]], [], [3])


def test_detection_rejects_invalid_score():
    with pytest.raises(ValueError):
        Detection((1, 1, 2, 2), 3, "car", 1.1)


def test_draw_detections_returns_bgr_copy(tmp_path):
    image = np.zeros((20, 30, 3), dtype=np.uint8)
    detection = Detection((2, 2, 15, 15), 3, "car", 0.9)

    rendered = draw_detections(image, (detection,))

    assert rendered.shape == image.shape
    assert not np.array_equal(rendered, image)
    assert np.array_equal(image, np.zeros((20, 30, 3), dtype=np.uint8))
    assert cv2.imwrite(str(tmp_path / "detection.png"), rendered)
