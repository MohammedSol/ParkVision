"""Register a new recording's validated ROI set once, without editing existing data."""

import os
from pathlib import Path

from parkvision.inference.worker import main
from parkvision.roi import RoiSet
from parkvision.storage.database import create_sqlite_engine, session_scope
from parkvision.storage.repositories import ParkingRepository


def register(database: Path, rois: RoiSet):
    if not database.is_file() or not rois.rois:
        raise ValueError("Expected a migrated database and nonempty recording layout")
    engine = create_sqlite_engine(database)
    try:
        with session_scope(engine) as session:
            repo = ParkingRepository(engine, session=session)
            if any(camera.id == rois.camera_id for camera in repo.list_cameras()):
                return
            repo.create_camera(rois.camera_id, "Parking recording")
            for item in rois.to_dict()["rois"]:
                repo.save_space(rois.camera_id, item["id"], item["points"])
    finally:
        engine.dispose()


if __name__ == "__main__":
    layout = RoiSet.load("/input/rois.json")
    if layout.camera_id != os.environ["PARKVISION_CAMERA"]:
        raise ValueError("Recording camera and layout differ")
    register(Path(os.environ["PARKVISION_DATABASE_PATH"]), layout)
    raise SystemExit(main())
