from datetime import UTC, datetime

import numpy as np

from parkvision.common import Detection
from parkvision.models import OccupancyPrediction
from parkvision.occupancy import (
    OccupancyEngine,
    OccupancyPolicy,
    OccupancyStatus,
)
from parkvision.roi import Resolution, Roi, RoiSet


def roi_set():
    return RoiSet(
        "demo-camera",
        Resolution(100, 100),
        (
            Roi("A01", ((10, 10), (40, 10), (40, 40), (10, 40))),
            Roi("A02", ((50, 10), (90, 10), (90, 40), (50, 40))),
        ),
    )


def test_box_detection_marks_overlapping_roi_occupied():
    engine = OccupancyEngine(roi_set(), OccupancyPolicy(confirmation_frames=1))
    detection = Detection((20, 20, 30, 30), 3, "car", 0.9)

    snapshot = engine.evaluate((detection,))

    assert snapshot.states["A01"].status is OccupancyStatus.OCCUPIED
    assert snapshot.states["A02"].status is OccupancyStatus.FREE
    assert snapshot.occupied_count == 1
    assert snapshot.known_count == 2
    assert snapshot.occupancy_ratio == 0.5


def test_mask_overlap_is_used_when_detection_mask_exists():
    mask = np.zeros((100, 100), dtype=np.bool_)
    mask[20:25, 20:25] = True
    detection = Detection((20, 20, 30, 30), 3, "car", 0.9, mask)
    engine = OccupancyEngine(
        roi_set(),
        OccupancyPolicy(overlap_threshold=0.0, confirmation_frames=1),
    )

    snapshot = engine.evaluate((detection,))

    assert snapshot.states["A01"].status is OccupancyStatus.OCCUPIED


def test_resnet_prediction_can_mark_unoverlapped_roi():
    engine = OccupancyEngine(roi_set(), OccupancyPolicy(confirmation_frames=1))
    prediction = OccupancyPrediction("OCCUPIED", (0.1, 0.9))

    snapshot = engine.evaluate(
        (),
        predictions={
            "A02": prediction,
        },
    )

    assert snapshot.states["A02"].status is OccupancyStatus.OCCUPIED


def test_low_confidence_prediction_is_unknown():
    engine = OccupancyEngine(
        roi_set(),
        OccupancyPolicy(
            occupied_threshold=0.8,
            free_threshold=0.8,
            confirmation_frames=1,
        ),
    )
    prediction = OccupancyPrediction("FREE", (0.55, 0.45))

    snapshot = engine.evaluate((), predictions={"A01": prediction})

    assert snapshot.states["A01"].status is OccupancyStatus.UNKNOWN
    assert snapshot.occupancy_ratio == 0.0


def test_status_change_requires_confirmation_frames():
    engine = OccupancyEngine(roi_set(), OccupancyPolicy(confirmation_frames=3))
    detection = Detection((20, 20, 30, 30), 3, "car", 0.9)

    first = engine.evaluate(())
    second = engine.evaluate((detection,))
    third = engine.evaluate((detection,))
    fourth = engine.evaluate((detection,))

    assert first.states["A01"].status is OccupancyStatus.FREE
    assert second.states["A01"].status is OccupancyStatus.FREE
    assert third.states["A01"].status is OccupancyStatus.FREE
    assert fourth.states["A01"].status is OccupancyStatus.OCCUPIED


def test_capture_loss_immediately_marks_every_roi_unknown():
    engine = OccupancyEngine(
        roi_set(),
        OccupancyPolicy(confirmation_frames=3, unknown_confirmation_frames=1),
    )
    timestamp = datetime(2026, 1, 1, tzinfo=UTC)

    snapshot = engine.evaluate((), capture_available=False, timestamp=timestamp)

    assert snapshot.timestamp == timestamp
    assert snapshot.unknown_count == 2
    assert snapshot.occupancy_ratio is None
    assert all(
        state.status is OccupancyStatus.UNKNOWN for state in snapshot.states.values()
    )


def test_empty_roi_set_has_no_known_occupancy_ratio():
    empty = RoiSet("demo-camera", Resolution(100, 100), ())
    engine = OccupancyEngine(empty, OccupancyPolicy(confirmation_frames=1))

    snapshot = engine.evaluate(())

    assert snapshot.states == {}
    assert snapshot.occupied_count == 0
    assert snapshot.known_count == 0
    assert snapshot.occupancy_ratio is None
