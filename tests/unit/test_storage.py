"""Repository behaviour with synthetic cameras and temporary SQLite files."""

from datetime import UTC, datetime, timedelta

import pytest

from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.errors import StorageConflictError, StorageNotFoundError
from parkvision.storage.models import Base
from parkvision.storage.repositories import ParkingRepository

NOW = datetime(2026, 1, 1, tzinfo=UTC)
POLYGON = [[0, 0], [2, 0], [1, 2]]


@pytest.fixture
def repo(tmp_path):
    engine = create_sqlite_engine(tmp_path / "unit.sqlite3")
    Base.metadata.create_all(engine)
    try:
        yield ParkingRepository(engine)
    finally:
        engine.dispose()


def test_camera_and_roi_lifecycle(repo):
    assert repo.create_camera("b", "B").enabled
    repo.create_camera("a", "A")
    assert [c.id for c in repo.list_cameras()] == ["a", "b"]
    with pytest.raises(StorageConflictError):
        repo.create_camera("a", "duplicate")
    repo.update_camera("a", name="new")
    assert repo.get_camera("a").name == "new"
    space = repo.save_space("a", "1", POLYGON)
    repo.set_space_active("a", "1", False)
    updated = repo.save_space("a", "1", POLYGON[::-1])
    assert updated.id == space.id and not updated.active
    repo.set_space_active("a", "1", True)
    assert repo.list_spaces("a")[0].polygon == POLYGON[::-1]
    repo.delete_camera("a")
    assert not repo.get_camera("a").enabled
    assert repo.update_camera("a", enabled=True).enabled


def test_missing_or_invalid_config(repo):
    with pytest.raises(StorageNotFoundError):
        repo.get_camera("x")
    with pytest.raises(StorageNotFoundError):
        repo.set_space_active("x", "1", True)
    with pytest.raises(ValueError):
        repo.save_space("x", "1", [[0, 0]])
    with pytest.raises(ValueError):
        repo.create_camera(" ", "x")
    with pytest.raises(ValueError):
        repo.save_snapshot(OccupancySnapshot("x", NOW, {}), " ")


def test_complete_active_set(repo):
    repo.create_camera("a", "A")
    repo.save_space("a", "1", POLYGON)
    assert repo.latest("a") is None
    missing = OccupancySnapshot("a", NOW, {})
    with pytest.raises(StorageConflictError):
        repo.save_snapshot(missing, "v1")
    assert repo.history("a") == []
    repo.set_space_active("a", "1", False)
    repo.save_snapshot(missing, "v1")
    assert repo.latest("a").snapshot.occupancy_ratio is None
    repo.delete_camera("a")
    with pytest.raises(StorageConflictError):
        repo.save_snapshot(OccupancySnapshot("a", NOW + timedelta(seconds=1), {}), "v1")


def test_history_bounds_and_stable_cursor(repo):
    def time(i):
        return NOW + timedelta(hours=i)

    def save(camera, i):
        state = OccupancyState("1", OccupancyStatus.UNKNOWN, 0, "fixture")
        repo.save_snapshot(OccupancySnapshot(camera, time(i), {"1": state}), "v1")

    for camera in ("a", "b"):
        repo.create_camera(camera, camera)
        repo.save_space(camera, "1", POLYGON)
        for i in (2, 0, 3, 1):
            save(camera, i)
    page = repo.history("a", start=time(1), end=time(3), limit=1)
    assert page[0].snapshot.timestamp == time(2)
    assert repo.history("a", limit=1, offset=1) == page
    save("a", 4)
    rest = repo.history("a", end=page[-1].snapshot.timestamp)
    assert [r.snapshot.timestamp for r in rest] == [time(1), time(0)]
    assert all(r.snapshot.camera_id == "a" for r in rest)
    assert repo.latest("b").snapshot.timestamp == time(3)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"start": NOW, "end": NOW},
        {"end": datetime(2026, 1, 1)},
        {"limit": 0},
        {"offset": -1},
        {"limit": 501},
    ],
)
def test_invalid_history(repo, kwargs):
    with pytest.raises(ValueError):
        repo.history("a", **kwargs)


def test_unavailable_database(tmp_path):
    from parkvision.storage.errors import StorageUnavailableError

    # A directory cannot be opened as a SQLite database file.
    engine = create_sqlite_engine(tmp_path)
    try:
        with pytest.raises(StorageUnavailableError):
            ParkingRepository(engine).list_cameras()
    finally:
        engine.dispose()
