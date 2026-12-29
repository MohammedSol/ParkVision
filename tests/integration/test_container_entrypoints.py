"""Backend container entrypoints against a fresh migrated SQLite database."""

from datetime import UTC, datetime

from infra.docker.check_worker import main as probe
from infra.docker.run_recording import register
from scripts.demo_api import migrate_new

from parkvision.inference.contracts import CameraStatus, WorkerStatus
from parkvision.inference.providers import MockProvider
from parkvision.roi import RoiSet
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.repositories import ParkingRepository


def test_registration_and_health(tmp_path, monkeypatch):
    db = tmp_path / "container.db"
    migrate_new(db)
    layout = RoiSet.load("configs/parking_demo.json")
    camera = layout.camera_id
    monkeypatch.setenv("PARKVISION_DATABASE_PATH", str(db))
    monkeypatch.setenv("PARKVISION_CAMERA", camera)
    monkeypatch.setenv("PARKVISION_WORKER_STALE_AFTER_SECONDS", "30")
    register(db, layout)
    engine = create_sqlite_engine(db)
    try:
        repo = ParkingRepository(engine)
        assert probe() == 1
        ids = tuple(x.roi_id for x in repo.list_spaces(camera))
        assert ids == tuple(r.id for r in layout.rois)
        now = datetime.now(UTC)
        repo.save_snapshot(MockProvider().predict(camera, ids, now), "mock-v1")
        repo.heartbeat(camera, WorkerStatus.RUNNING, CameraStatus.ONLINE, now)
        assert probe() == 0
        repo.heartbeat(camera, WorkerStatus.STOPPED, CameraStatus.OFFLINE, now)
        assert probe() == 1
        repo.set_space_active(camera, ids[0], False)
        register(db, layout)
        assert not repo.list_spaces(camera)[0].active
    finally:
        engine.dispose()
