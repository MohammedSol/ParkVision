"""Persistence through real Alembic migrations on disposable databases."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.errors import StorageConflictError, StorageConsistencyError
from parkvision.storage.repositories import ParkingRepository


@pytest.fixture
def repository(tmp_path, monkeypatch):
    path = tmp_path / "history.sqlite3"
    monkeypatch.setenv("PARKVISION_DATABASE_PATH", str(path))
    command.upgrade(
        Config(str(Path(__file__).resolve().parents[2] / "alembic.ini")), "head"
    )
    engine = create_sqlite_engine(path)
    try:
        repo = ParkingRepository(engine)
        repo.create_camera("c", "Camera")
        for i, roi in enumerate(("A", "B", "C")):
            repo.save_space("c", roi, [[i, 0], [i + 1, 0], [i, 1]])
        yield repo, path
    finally:
        engine.dispose()


def capture():
    return OccupancySnapshot(
        "c",
        datetime.fromisoformat("2026-02-01T01:00:00+01:00"),
        {
            roi: OccupancyState(roi, status, 0.8, "fixture")
            for roi, status in zip("ABC", OccupancyStatus, strict=True)
        },
    )


def test_reopen_replay_and_deactivation(repository):
    repo, path = repository
    original = capture()
    key = repo.save_snapshot(original, "pipeline-v1")
    repo.engine.dispose()
    engine = create_sqlite_engine(path)
    try:
        reopened = ParkingRepository(engine)
        record = reopened.latest("c")
        assert record.id == key
        assert record.pipeline_version == "pipeline-v1"
        assert record.snapshot == original
        assert record.snapshot.timestamp.tzinfo is UTC
        assert record.snapshot.occupancy_ratio == 0.5
        assert reopened.save_snapshot(original, "pipeline-v1") == key
        with pytest.raises(StorageConflictError):
            reopened.save_snapshot(original, "pipeline-v2")
        changed = OccupancySnapshot(
            "c",
            original.timestamp,
            {
                **original.states,
                "A": OccupancyState("A", original.states["A"].status, 0.1, "new"),
            },
        )
        with pytest.raises(StorageConflictError):
            reopened.save_snapshot(changed, "pipeline-v1")
        reopened.set_space_active("c", "A", False)
        reopened.delete_camera("c")
        assert reopened.history("c") == [record]
        assert reopened.save_snapshot(original, "pipeline-v1") == key
    finally:
        engine.dispose()


def test_failure_on_second_observation_rolls_back_everything(repository):
    repo, _ = repository
    with repo.engine.begin() as conn:
        conn.execute(
            text("""
            CREATE TRIGGER fail_second BEFORE INSERT ON space_observations
            WHEN (SELECT count(*) FROM space_observations) = 1
            BEGIN SELECT RAISE(ABORT, 'injected failure'); END
        """)
        )
    with pytest.raises(StorageConflictError) as error:
        repo.save_snapshot(capture(), "v1")
    assert "injected failure" in str(error.value.__cause__)
    with repo.engine.begin() as conn:
        assert conn.scalar(text("SELECT count(*) FROM space_observations")) == 0
        assert conn.scalar(text("SELECT count(*) FROM occupancy_snapshots")) == 0
        conn.execute(text("DROP TRIGGER fail_second"))
    repo.save_snapshot(capture(), "v1")
    assert repo.latest("c").snapshot == capture()


def test_detect_missing_observation(repository):
    repo, _ = repository
    repo.save_snapshot(capture(), "v1")
    with repo.engine.begin() as conn:
        conn.execute(text("DELETE FROM space_observations WHERE status='UNKNOWN'"))
    with pytest.raises(StorageConsistencyError):
        repo.latest("c")
