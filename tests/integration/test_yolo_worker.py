"""Exercise the real worker path with injected capture and detections only."""

import asyncio
from datetime import UTC, datetime, timedelta
from itertools import groupby
from unittest.mock import Mock

import httpx
import numpy as np
import pytest
from scripts.demo_api import initialize

from parkvision.acquisition import IpWebcamSource, VideoFileSource
from parkvision.inference import yolo
from parkvision.inference.contracts import CameraStatus, WorkerStatus
from parkvision.inference.frame_store import read_frame
from parkvision.inference.worker import Worker
from parkvision.roi import RoiSet
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.repositories import ParkingRepository
from parkvision_api.config import Settings
from parkvision_api.main import create_app

CAM = "CAM-01"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    db = tmp_path / "test.db"
    initialize(db)
    engine = create_sqlite_engine(db)
    repo = ParkingRepository(engine)
    rois = RoiSet.from_dict(
        {
            "camera_id": CAM,
            "resolution": {"width": 320, "height": 160},
            "rois": [
                {"id": r.roi_id, "points": r.polygon} for r in repo.list_spaces(CAM)
            ],
        }
    )
    loader = Mock()
    loader.return_value.detect.return_value = ()
    monkeypatch.setattr(yolo, "_load_detector", loader)
    try:
        yield repo, rois, loader
    finally:
        engine.dispose()


def capture(n):
    cap = Mock()
    cap.isOpened.return_value = True
    cap.read.side_effect = [
        (True, np.zeros((160, 320, 3), np.uint8)) for _ in range(n)
    ] + [(False, None)]
    return cap


def test_recording_eof_frame_and_freshness(setup, tmp_path):
    repo, rois, loader = setup
    ts = datetime.now(UTC) - timedelta(seconds=1)
    cap = capture(1)
    source = VideoFileSource(
        "recording", CAM, capture_factory=lambda _: cap, clock=lambda: ts
    )
    provider = yolo.YOLOv8sProvider(source, rois)
    worker = Worker(repo, CAM, provider, frames_dir=tmp_path, interval=0.001)
    app = create_app(
        Settings(
            _env_file=None, database_path=tmp_path / "test.db", frames_dir=tmp_path
        )
    )

    async def request():
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            return await client.get("/api/v1/cameras/CAM-01/frame")

    heartbeat = repo.heartbeat
    replies = []

    def notify(*args):
        heartbeat(*args)
        if args[2] == CameraStatus.ONLINE:
            replies.append(asyncio.run(request()))

    repo.heartbeat = notify
    assert worker.run() == 0
    stored = repo.latest(CAM)
    assert stored.snapshot.timestamp == ts
    assert stored.snapshot.known_count == 3
    assert provider.pipeline_version == stored.pipeline_version
    response = replies[0]
    assert response.status_code == 200
    assert response.headers["x-frame-synthetic"] == "false"
    assert int(response.headers["x-snapshot-id"]) == stored.id
    assert response.content == read_frame(tmp_path, stored)
    assert b'"synthetic":false' in response.content
    assert asyncio.run(request()).status_code == 409
    assert repo.worker_state(CAM).status == WorkerStatus.STOPPED
    assert repo.worker_state(CAM).camera_status == CameraStatus.OFFLINE
    loader.return_value.detect.assert_called_once()
    cap.release.assert_called_once()


def test_ip_reconnect_without_reload_or_false_free(setup, tmp_path):
    repo, rois, loader = setup
    first, second = capture(1), capture(3)
    factory = Mock(side_effect=[first, second])
    source = IpWebcamSource(
        "http://test/video", CAM, capture_factory=factory, max_reconnect_attempts=0
    )
    provider = yolo.YOLOv8sProvider(source, rois)
    worker = Worker(
        repo, CAM, provider, frames_dir=tmp_path, interval=0.001, retry_delay=0.001
    )
    heartbeat = repo.heartbeat
    seen = []
    saves = []

    def notify(*args):
        heartbeat(*args)
        seen.append(args[2])
        if args[2] == CameraStatus.RECONNECTING:
            assert repo.latest(CAM).snapshot == saves[0]
            assert repo.worker_state(CAM).last_error == "SourceUnavailableError"
        if args[2] == CameraStatus.ONLINE:
            record = repo.latest(CAM)
            read_frame(tmp_path, record)
            if not saves or saves[-1].timestamp != record.snapshot.timestamp:
                saves.append(record.snapshot)
            if len(saves) == 4:
                worker.stop()

    repo.heartbeat = notify
    assert worker.run() == 0
    assert [key for key, _ in groupby(seen)] == [
        "OFFLINE",
        "ONLINE",
        "RECONNECTING",
        "ONLINE",
        "OFFLINE",
    ]
    assert [s.known_count for s in saves] == [3, 0, 0, 3]
    assert saves[1].occupancy_ratio is None
    assert loader.call_count == 1 and loader.return_value.detect.call_count == 4
    assert factory.call_count == 2
    first.release.assert_called_once()
    second.release.assert_called_once()


def test_database_geometry_change_prevents_prediction(setup):
    repo, rois, loader = setup
    source = VideoFileSource("recording", CAM, capture_factory=lambda _: capture(1))
    provider = yolo.YOLOv8sProvider(source, rois)
    spaces = repo.list_spaces(CAM)
    repo.save_space(CAM, spaces[0].roi_id, spaces[1].polygon)
    previous = repo.latest(CAM)
    assert Worker(repo, CAM, provider).run() == 1
    assert repo.latest(CAM) == previous
    loader.return_value.detect.assert_not_called()


def test_geometry_edit_during_inference_rolls_back(setup):
    repo, rois, loader = setup
    spaces = repo.list_spaces(CAM)

    def edit(frame):
        repo.save_space(CAM, spaces[0].roi_id, spaces[1].polygon)
        return ()

    loader.return_value.detect.side_effect = edit
    source = VideoFileSource("recording", CAM, capture_factory=lambda _: capture(1))
    provider = yolo.YOLOv8sProvider(source, rois)
    previous = repo.latest(CAM)
    assert Worker(repo, CAM, provider).run() == 1
    assert repo.latest(CAM) == previous
    loader.return_value.detect.assert_called_once()
