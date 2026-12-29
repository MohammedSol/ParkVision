"""Unit tests for the lightweight Sprint 7 contracts."""

import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.inference.contracts import CameraStatus, WorkerStatus
from parkvision.storage.errors import StorageError, StorageUnavailableError
from parkvision_api.errors import CameraNotFoundError, SpaceNotFoundError

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_snapshot_wire_format_and_utc():
    states = {
        status.value: OccupancyState(status.value, status, 0.9, "fixture")
        for status in OccupancyStatus
    }
    snapshot = OccupancySnapshot(
        "cam", datetime.fromisoformat("2026-01-01T01:00:00+01:00"), states
    )
    states.clear()
    assert snapshot.timestamp.tzinfo is UTC
    assert json.loads(json.dumps(snapshot.to_dict())) == {
        "camera_id": "cam",
        "timestamp": "2026-01-01T00:00:00+00:00",
        "states": {
            key: dict(roi_id=key, status=key, confidence=0.9, evidence="fixture")
            for key in ("FREE", "OCCUPIED", "UNKNOWN")
        },
        "occupied_count": 1,
        "known_count": 2,
        "unknown_count": 1,
        "occupancy_ratio": 0.5,
    }


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [([], None), (["UNKNOWN"], None), (["FREE"], 0.0), (["OCCUPIED"], 1.0)],
)
def test_ratio(statuses, expected):
    states = {s: OccupancyState(s, s, 1, "fixture") for s in statuses}
    result = OccupancySnapshot("cam", NOW, states)
    assert json.loads(json.dumps(result.to_dict()))["occupancy_ratio"] == expected


@pytest.mark.parametrize("confidence", [-0.1, 1.01, float("nan")])
def test_invalid_confidence(confidence):
    with pytest.raises(ValueError, match="confidence"):
        OccupancyState("a", OccupancyStatus.FREE, confidence, "fixture")


def test_invalid_state_or_snapshot():
    with pytest.raises(ValueError):
        OccupancyState("a", "INVALID", 1, "fixture")
    with pytest.raises(ValueError, match="roi_id"):
        OccupancyState(" ", OccupancyStatus.UNKNOWN, 0, "fixture")
    with pytest.raises(ValueError, match="camera_id"):
        OccupancySnapshot("", NOW, {})
    with pytest.raises(ValueError, match="timezone"):
        OccupancySnapshot("cam", NOW.replace(tzinfo=None), {})
    state = OccupancyState("a", OccupancyStatus.FREE, 1, "fixture")
    with pytest.raises(ValueError, match="roi_id"):
        OccupancySnapshot("cam", NOW, {"b": state})


def test_lifecycle_and_errors():
    assert set(CameraStatus) == {"ONLINE", "OFFLINE", "RECONNECTING"}
    assert set(WorkerStatus) == {"STARTING", "RUNNING", "STOPPED", "ERROR"}
    assert issubclass(StorageUnavailableError, StorageError)
    assert issubclass(CameraNotFoundError, LookupError)
    assert issubclass(SpaceNotFoundError, LookupError)


def test_contracts_without_site_packages():
    root = Path(__file__).resolve().parents[2]
    subprocess.run(
        [
            sys.executable,
            "-I",
            "-S",
            "-c",
            "import sys; sys.path[:0] = sys.argv[1:]; "
            "import parkvision.contracts.occupancy, parkvision.inference.contracts, "
            "parkvision.storage.errors, parkvision_api.errors",
            str(root / "src"),
            str(root / "apps/api"),
        ],
        check=True,
    )
