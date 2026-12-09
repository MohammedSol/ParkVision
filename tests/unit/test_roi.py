from pathlib import Path

import cv2
import numpy as np
import pytest

from parkvision.roi import Resolution, Roi, RoiManager, RoiSet, draw_rois


def valid_roi(roi_id="A01"):
    return Roi(roi_id, ((10, 10), (40, 10), (40, 40), (10, 40)))


def test_valid_roi_round_trips_through_json(tmp_path):
    roi_set = RoiSet("demo-camera", Resolution(100, 80), (valid_roi(),))
    path = tmp_path / "rois.json"

    roi_set.save(path)
    loaded = RoiSet.load(path)

    assert loaded.to_dict() == roi_set.to_dict()
    assert loaded.rois[0].id == "A01"
    assert loaded.rois[0].points == roi_set.rois[0].points


def test_example_contract_is_valid():
    path = Path(__file__).parents[2] / "configs" / "parking_spaces.example.json"

    roi_set = RoiSet.load(path)

    assert roi_set.camera_id == "demo-camera"
    assert roi_set.resolution == Resolution(640, 360)
    assert roi_set.rois[0].id == "A01"


def test_example_contract_matches_reference_image():
    root = Path(__file__).parents[2]
    roi_set = RoiSet.load(root / "configs" / "parking_spaces.example.json")
    image = cv2.imread(str(root / "data" / "samples" / "reference.png"))

    annotated = draw_rois(image, roi_set)

    assert annotated.shape == image.shape


def test_manager_adds_and_removes_rois():
    manager = RoiManager("demo-camera", Resolution(100, 80))
    manager.add(valid_roi())
    manager.remove("A01")

    assert manager.roi_set.rois == ()
    with pytest.raises(KeyError):
        manager.remove("missing")


@pytest.mark.parametrize(
    "points",
    [
        ((10, 10), (40, 40), (10, 40), (40, 10)),  # self-intersection
        ((10, 10), (20, 20), (30, 30)),  # collinear
        ((10, 10), (40, 10), (40, 10), (10, 40)),  # duplicate point
    ],
)
def test_invalid_geometry_is_rejected(points):
    with pytest.raises(ValueError):
        Roi("invalid", points)


def test_points_must_stay_inside_resolution():
    with pytest.raises(ValueError, match="outside"):
        RoiSet(
            "demo-camera",
            Resolution(100, 80),
            (Roi("A01", ((10, 10), (100, 10), (40, 40))),),
        )


def test_roi_ids_must_be_unique():
    with pytest.raises(ValueError, match="unique"):
        RoiSet(
            "demo-camera",
            Resolution(100, 80),
            (valid_roi("A01"), valid_roi("A01")),
        )


def test_resolution_must_be_positive():
    with pytest.raises(ValueError):
        Resolution(0, 80)


def test_draw_rois_returns_annotated_copy():
    roi_set = RoiSet("demo-camera", Resolution(100, 80), (valid_roi(),))
    image = np.zeros((80, 100, 3), dtype=np.uint8)

    annotated = draw_rois(image, roi_set)

    assert annotated.shape == image.shape
    assert annotated.dtype == np.uint8
    assert not np.array_equal(annotated, image)
    assert np.array_equal(image, np.zeros((80, 100, 3), dtype=np.uint8))
    assert annotated[10, 10].tolist() == [0, 255, 0]


def test_draw_requires_matching_bgr_resolution():
    roi_set = RoiSet("demo-camera", Resolution(100, 80), (valid_roi(),))
    with pytest.raises(ValueError, match="resolution"):
        draw_rois(np.zeros((60, 100, 3), dtype=np.uint8), roi_set)


def test_rendered_roi_can_be_saved_as_png(tmp_path):
    roi_set = RoiSet("demo-camera", Resolution(100, 80), (valid_roi(),))
    rendered = RoiManager("demo-camera", Resolution(100, 80), roi_set.rois).draw(
        np.zeros((80, 100, 3), dtype=np.uint8)
    )
    output = tmp_path / "annotated.png"

    assert cv2.imwrite(str(output), rendered)
    assert output.exists()
