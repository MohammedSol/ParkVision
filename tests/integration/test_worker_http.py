"""Real loopback HTTP during mock operation and an unavailable video source."""

from unittest.mock import Mock

from scripts.check_video_e2e import api
from scripts.demo_api import initialize

from parkvision.acquisition import VideoFileSource
from parkvision.inference import yolo
from parkvision.inference.providers import MockProvider
from parkvision.inference.worker import Worker
from parkvision.roi import RoiSet
from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.repositories import ParkingRepository


def test_mock_then_unavailable_video_over_http(tmp_path, monkeypatch):
    db = tmp_path / "run.db"
    initialize(db)
    engine = create_sqlite_engine(db)
    repo = ParkingRepository(engine)
    camera = "CAM-01"
    url = "/api/v1/cameras/CAM-01/"
    frames = tmp_path / "frames"
    try:
        with api(tmp_path) as client:
            worker = Worker(repo, camera, MockProvider(), frames_dir=frames)
            heartbeat = repo.heartbeat
            responses = []

            def observe(*args):
                heartbeat(*args)
                if args[2] == "ONLINE":
                    responses.append(client.get(url + "frame"))
                    worker.stop()
                if args[2] == "RECONNECTING":
                    responses.append(client.get(url + "frame"))
                    assert client.get(url + "occupancy").json()["is_stale"]
                    assert (
                        client.get(url + "status").json()["camera_status"]
                        == "RECONNECTING"
                    )

            repo.heartbeat = observe
            assert worker.run() == 0
            assert responses[0].status_code == 200
            assert responses[0].headers["x-frame-synthetic"] == "true"
            previous = repo.latest(camera)
            assert previous.pipeline_version == "mock-v1"
            # Use the existing demo fixture's polygons. No frame should reach YOLO.
            layout = RoiSet.from_dict(
                {
                    "camera_id": camera,
                    "resolution": {"width": 960, "height": 540},
                    "rois": [
                        {"id": s.roi_id, "points": s.polygon}
                        for s in repo.list_spaces(camera)
                    ],
                }
            )
            detector = Mock()
            monkeypatch.setattr(yolo, "_load_detector", lambda *args: detector)
            source = VideoFileSource(tmp_path / "missing.mp4", camera)
            provider = yolo.YOLOv8sProvider(source, layout)
            failed = Worker(
                repo, camera, provider, frames_dir=frames, retry_delay=0.01, retries=1
            )
            assert failed.run() == 1
            detector.detect.assert_not_called()
            assert len(responses) >= 2 and all(
                r.status_code == 409 for r in responses[1:]
            )
            status = client.get(url + "status").json()
            assert status["worker_status"] == "ERROR"
            assert status["camera_status"] == "OFFLINE"
            assert status["last_error"] == "SourceUnavailableError"
            assert repo.latest(camera) == previous
            assert client.get(url + "frame").status_code == 409
    finally:
        engine.dispose()
