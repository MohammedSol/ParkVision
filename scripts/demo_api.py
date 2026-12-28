"""Build an isolated synthetic Swagger demo. Refuse any existing database."""

import argparse
import os
from datetime import UTC, datetime
from pathlib import Path

from alembic import command
from alembic.config import Config

from parkvision.contracts.occupancy import (
    OccupancySnapshot,
    OccupancyState,
    OccupancyStatus,
)
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.repositories import ParkingRepository


def migrate_new(path: Path) -> None:
    path = path.resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=False)
    previous = os.environ.get("PARKVISION_DATABASE_PATH")
    os.environ["PARKVISION_DATABASE_PATH"] = str(path)
    try:
        command.upgrade(
            Config(str(Path(__file__).resolve().parents[1] / "alembic.ini")), "head"
        )
    finally:
        if previous is None:
            os.environ.pop("PARKVISION_DATABASE_PATH", None)
        else:
            os.environ["PARKVISION_DATABASE_PATH"] = previous


def initialize(path: Path) -> None:
    migrate_new(path)
    engine = create_sqlite_engine(path)
    try:
        repo = ParkingRepository(engine)
        repo.create_camera("CAM-01", "Demo parking")
        repo.create_camera("CAM-02", "No captures")
        for i, roi in enumerate(("A01", "A02", "A03")):
            x = i * 100
            repo.save_space(
                "CAM-01", roi, [[x, 0], [x + 90, 0], [x + 90, 100], [x, 100]]
            )
        for hour, values in enumerate(
            (
                ("UNKNOWN", "UNKNOWN", "UNKNOWN"),
                ("FREE", "FREE", "OCCUPIED"),
                ("OCCUPIED", "FREE", "UNKNOWN"),
            ),
            start=8,
        ):
            states = {
                f"A0{i}": OccupancyState(
                    f"A0{i}",
                    OccupancyStatus(status),
                    0.0 if status == "UNKNOWN" else 0.95,
                    "synthetic",
                )
                for i, status in enumerate(values, 1)
            }
            repo.save_snapshot(
                OccupancySnapshot(
                    "CAM-01", datetime(2026, 1, 1, hour, tzinfo=UTC), states
                ),
                "synthetic-v1",
            )
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    args = parser.parse_args()
    initialize(args.database)
    print(f"Demo database ready: {args.database.resolve()}")
