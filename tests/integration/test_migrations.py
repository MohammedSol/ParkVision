"""Exercise the schema exclusively on disposable SQLite databases."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError, StatementError

from parkvision.storage.database import create_sqlite_engine, session_scope
from parkvision.storage.models import (
    Base,
    Camera,
    OccupancySnapshot,
    ParkingSpace,
    SpaceObservation,
)


@pytest.fixture
def migrated(tmp_path, monkeypatch):
    path = tmp_path / "nested" / "test.sqlite3"
    monkeypatch.setenv("PARKVISION_DATABASE_PATH", str(path))
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    command.upgrade(config, "head")
    assert path.is_file()
    engine = create_sqlite_engine(path)
    try:
        yield engine, config
    finally:
        engine.dispose()


def test_empty_database_upgrade_and_downgrade(migrated):
    engine, config = migrated
    command.upgrade(config, "head")
    command.check(config)
    schema = inspect(engine)
    assert set(schema.get_table_names()) == set(Base.metadata.tables) | {
        "alembic_version"
    }
    assert schema.get_indexes("occupancy_snapshots")[0]["column_names"] == [
        "camera_id",
        "captured_at",
    ]
    with engine.connect() as connection:
        assert connection.scalar(text("PRAGMA journal_mode")) == "wal"
        assert connection.scalar(text("PRAGMA foreign_keys")) == 1
    command.downgrade(config, "base")
    assert set(inspect(engine).get_table_names()) == {"alembic_version"}


def test_session_utc_and_rollback(migrated):
    engine, _ = migrated
    with session_scope(engine) as session:
        session.add(
            Camera(
                id="a",
                name="A",
                created_at=datetime.fromisoformat("2026-01-01T01:00:00+01:00"),
            )
        )
    with (
        pytest.raises(StatementError, match="timezone-aware"),
        session_scope(engine) as session,
    ):
        session.add(Camera(id="b", name="B"))
        session.flush()
        session.add(Camera(id="c", name="C", created_at=datetime(2026, 1, 1)))
    with session_scope(engine) as session:
        assert session.get(Camera, "a").created_at == datetime(2026, 1, 1, tzinfo=UTC)
        assert session.get(Camera, "b") is None


def snapshot(known, occupied, ratio):
    return OccupancySnapshot(
        camera_id="a",
        captured_at=datetime.now(UTC),
        known_count=known,
        occupied_count=occupied,
        unknown_count=1,
        occupancy_ratio=ratio,
        pipeline_version="fixture",
    )


@pytest.mark.parametrize(
    ("known", "occupied", "ratio"),
    [(0, 0, 0.0), (1, 0, None), (2, 1, 1.0), (1, 2, 2.0)],
)
def test_inconsistent_counts_rejected(migrated, known, occupied, ratio):
    engine, _ = migrated
    with session_scope(engine) as session:
        session.add(Camera(id="a", name="A"))
    with pytest.raises(IntegrityError, match="CHECK"), session_scope(engine) as session:
        session.add(snapshot(known, occupied, ratio))


def test_space_must_belong_to_snapshot_camera(migrated):
    engine, _ = migrated
    with session_scope(engine) as session:
        session.add_all([Camera(id=k, name=k) for k in ("a", "b")])
        session.flush()
        session.add(snapshot(0, 0, None))
        for i, k in enumerate(("a", "b"), 1):
            session.add(
                ParkingSpace(
                    id=i, camera_id=k, roi_id="1", polygon=[[0, 0], [1, 0], [1, 1]]
                )
            )

    def observation(space_id):
        return SpaceObservation(
            camera_id="a",
            snapshot_id=1,
            space_id=space_id,
            status="UNKNOWN",
            confidence=0,
            evidence="fixture",
        )

    with session_scope(engine) as session:
        session.add(observation(1))
    with (
        pytest.raises(IntegrityError, match="FOREIGN KEY"),
        session_scope(engine) as session,
    ):
        session.add(observation(2))
