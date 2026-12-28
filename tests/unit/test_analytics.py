"""Hand-checkable examples with unequal spacing and unequal bucket sizes."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import delete, select

from parkvision.analytics.aggregates import bucket_bounds, summarize
from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.storage.database import create_sqlite_engine, session_scope
from parkvision.storage.models import Base, OccupancyAggregate
from parkvision.storage.repositories import ParkingRepository


def test_boundary():
    t = datetime.fromisoformat("2026-01-02T00:59:59.999999+01:00")
    assert bucket_bounds(t, "hour") == (
        datetime(2026, 1, 1, 23, tzinfo=UTC),
        datetime(2026, 1, 2, tzinfo=UTC),
    )
    assert bucket_bounds(t, "day")[0] == datetime(2026, 1, 1, tzinfo=UTC)
    with pytest.raises(ValueError):
        bucket_bounds(t.replace(tzinfo=None), "hour")


@pytest.fixture
def repo(tmp_path):
    engine = create_sqlite_engine(tmp_path / "analytics.db")
    Base.metadata.create_all(engine)
    try:
        result = ParkingRepository(engine)
        result.create_camera("a", "A")
        result.save_space("a", "1", [[0, 0], [0, 2], [1, 1]])
        yield result
    finally:
        engine.dispose()


def save(repo, time, status):
    state = OccupancyState("1", OccupancyStatus(status), 1, "synthetic")
    repo.save_snapshot(
        OccupancySnapshot("a", datetime.fromisoformat(time), {"1": state}), "fixture"
    )


def test_rate_mean_and_partial_bucket(repo):
    save(repo, "2026-01-01T08:00Z", "FREE")
    save(repo, "2026-01-01T08:59Z", "OCCUPIED")
    save(repo, "2026-01-01T08:15Z", "UNKNOWN")
    save(repo, "2026-01-01T09:00Z", "OCCUPIED")
    hours = repo.analytics("a", "hour")
    assert [b.average_occupancy for b in hours] == [0.5, 1]
    for group in (hours, repo.analytics("a", "day")):
        stats = summarize(group)
        assert stats.average_occupancy == pytest.approx(2 / 3)
        assert (stats.minimum, stats.maximum, stats.coverage) == (0, 1, 0.75)
    selected = repo.analytics(
        "a",
        "hour",
        start=datetime.fromisoformat("2026-01-01T08:59Z"),
        end=datetime.fromisoformat("2026-01-01T09:00Z"),
    )
    assert len(selected) == 1 and selected[0].average_occupancy == 1


def test_rebuild_and_retry(repo):
    def rows():
        with session_scope(repo.engine) as session:
            return session.execute(
                select(
                    OccupancyAggregate.granularity,
                    OccupancyAggregate.bucket_start,
                    OccupancyAggregate.sample_count,
                    OccupancyAggregate.average_occupancy,
                ).order_by(
                    OccupancyAggregate.granularity, OccupancyAggregate.bucket_start
                )
            ).all()

    save(repo, "2026-01-01T23:59:59.999999Z", "UNKNOWN")
    save(repo, "2026-01-02T01:00:00+01:00", "OCCUPIED")
    save(repo, "2026-01-02T00:00Z", "OCCUPIED")
    save(repo, "2026-01-02T00:30Z", "FREE")
    original = rows()
    assert len(original) == 4
    assert [(r.sample_count, r.average_occupancy) for r in original] == [
        (0, None),
        (2, 0.5),
    ] * 2
    with session_scope(repo.engine) as session:
        session.execute(delete(OccupancyAggregate))
    for _ in range(2):
        repo.refresh_aggregates("a")
        assert rows() == original
        assert len(repo.history("a")) == 3


def test_failed_daily_write_rolls_back_capture_and_hour(repo):
    from sqlalchemy import text

    from parkvision.storage.errors import StorageConflictError

    with repo.engine.begin() as connection:
        connection.execute(
            text("""
            CREATE TRIGGER fail_day BEFORE INSERT ON occupancy_aggregates
            WHEN NEW.granularity = 'day'
            BEGIN SELECT RAISE(ABORT, 'synthetic test'); END
        """)
        )
    with pytest.raises(StorageConflictError):
        save(repo, "2026-01-01T08:00Z", "FREE")
    assert repo.latest("a") is None
    with session_scope(repo.engine) as session:
        assert session.scalar(select(OccupancyAggregate)) is None
