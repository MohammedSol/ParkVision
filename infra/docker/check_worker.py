"""Worker health probe using the same freshness policy as the HTTP API."""

import os
from pathlib import Path

from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.repositories import ParkingRepository
from parkvision_api.services.monitoring import freshness


def main():
    path = Path(os.environ["PARKVISION_DATABASE_PATH"])
    if not path.is_file():
        return 1
    engine = create_sqlite_engine(path)
    try:
        repo = ParkingRepository(engine)
        camera = os.environ["PARKVISION_CAMERA"]
        state = repo.worker_state(camera)
        latest = repo.latest(camera)
        timeout = int(os.environ["PARKVISION_WORKER_STALE_AFTER_SECONDS"])
        return int(
            latest is None
            or freshness(
                state,
                latest.snapshot.timestamp,
                timeout,
                enabled=repo.get_camera(camera).enabled,
            )
            is not False
        )
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
