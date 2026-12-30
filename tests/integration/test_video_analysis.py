import json
import time
from threading import Event
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from parkvision.inference.video_analysis import inspect_clip, samples
from parkvision_api.config import Settings
from parkvision_api.main import create_app

URL = "/api/v1/analyze/video"
DOC = {
    "camera_id": "lot",
    "resolution": {"width": 96, "height": 64},
    "rois": [{"id": "A01", "points": [[0, 0], [40, 0], [40, 40], [0, 40]]}],
}


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "lot.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 2, (96, 64))
    for n in range(8):
        writer.write(np.full((64, 96, 3), n * 20, dtype=np.uint8))
    writer.release()
    return path


@pytest.fixture
def api(tmp_path, monkeypatch):
    detector = Mock()
    detector.detect.return_value = []
    load = Mock(return_value=detector)
    monkeypatch.setattr("parkvision.inference.image_analysis._load_detector", load)
    app = create_app(
        Settings(
            _env_file=None,
            database_path=tmp_path / "test.db",
            video_max_mb=1,
            video_analysis_enabled=True,
            image_analysis_enabled=True,
        )
    )
    with TestClient(app) as client:
        yield client, load, detector
    assert not app.state.video_analysis.root.exists()


def upload(c, clip):
    r = c.post(URL + "/preview", files={"video": (clip.name, clip.read_bytes())})
    assert r.status_code == 200, r.text[:200]
    d = r.json()
    assert d["frames"] == 8 and d["duration"] == 4
    assert d["first_frame"].startswith("data:image/jpeg;base64,")
    return {"upload_id": d["upload_id"], "rois": json.dumps(DOC)}


def start(c, data):
    response = c.post(URL, json=data)
    assert response.status_code == 202, response.text
    return URL + "/" + response.json()["job_id"]


def wait(c, url):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        state = c.get(url + "/status").json()
        if state["state"] not in {"PROCESSING", "PENDING"}:
            return state
        time.sleep(0.05)
    pytest.fail("Job timeout")


def test_validation(api, clip):
    c, load, _ = api
    for name, data, status in [
        ("x.mov", b"x", 415),
        ("x.mp4", b"broken", 422),
        ("x.avi", b"x" * 1048577, 413),
    ]:
        assert (
            c.post(URL + "/preview", files={"video": (name, data)}).status_code
            == status
        )
    with pytest.raises(ValueError):
        inspect_clip(clip, 3)
    payload = upload(c, clip)
    bad = {**DOC, "resolution": {"width": 95, "height": 64}}
    assert c.post(URL, json={**payload, "rois": json.dumps(bad)}).status_code == 422
    assert c.get(URL + "/bad/status").status_code == 422
    for value in (False, True, None, 0, 4, -1, 1.5, "2"):
        response = c.post(URL, json={**payload, "confirmation_frames": value})
        assert response.status_code == 422
        assert response.json()["detail"][0]["loc"][-1] == "confirmation_frames"
    load.assert_not_called()


def test_sampling():
    times = [0, 0.3, 0.7, 1.1, 1.48, 2.2]
    assert list(samples(times, "1")) == [0, 3, 5]
    assert list(samples(times, "0.5")) == [0, 5]
    assert list(samples(times, "2")) == [0, 2, 3, 5]
    assert list(samples(times, "all")) == list(range(6))


def test_processing(api, clip, tmp_path):
    pytest.importorskip("imageio_ffmpeg")
    c, load, mock = api
    payload = upload(c, clip)
    box = [Mock(label="car", score=0.9, box=(0, 0, 40, 40))]
    mock.detect.side_effect = [[], box, box, box, [], [], [], []]
    url = start(c, payload)
    state = wait(c, url)
    assert state["state"] == "COMPLETED"
    assert state["processed"] == state["total"] == 4
    d = c.get(url + "/results").json()
    assert [r["occupied"] for r in d["observations"]] == [0, 0, 0, 1]
    assert [r["time"] for r in d["observations"]] == [0, 1, 2, 3]
    assert (d["mean_ratio"], d["min_ratio"], d["max_ratio"]) == (0.25, 0, 1)
    assert c.get(url + "/diagnostics/1").status_code == 404
    first = c.get(url + "/diagnostics/2").json()
    assert first["preview"].startswith("data:image/jpeg;base64,")
    assert first["regions"][0]["raw"] == "OCCUPIED"
    assert first["regions"][0]["final"] == "FREE"
    assert first["confirmation_frames"] == d["confirmation_frames"] == 3
    assert first["stabilization_mode"] == d["stabilization_mode"] == "Stable"
    assert first["vehicles"][0]["box"] == [0, 0, 40, 40]
    assert c.get(url + "/diagnostics/6").json()["regions"][0]["final"] == "OCCUPIED"
    assert mock.detect.call_count == 4
    partial = c.get(url + "/download", headers={"Range": "bytes=0-31"})
    assert partial.status_code == 206 and len(partial.content) == 32
    assert partial.headers["content-range"].startswith("bytes 0-31/")
    path = tmp_path / "out.mp4"
    path.write_bytes(c.get(url + "/download").content)
    assert inspect_clip(path, 5)[0].duration == 4
    url = start(c, payload)
    assert wait(c, url)["state"] == "COMPLETED"
    assert c.get(url + "/results").json()["observations"][0]["free"] == 1
    load.assert_called_once()
    service = c.app.state.video_analysis
    for j in service.jobs.values():
        j.ended -= 2000
        j.source.touched -= 2000
    service.cleanup()
    assert not list(service.root.iterdir())
    assert c.get(url + "/status").status_code == 404


def test_modes_are_job_local(api, clip):
    pytest.importorskip("imageio_ffmpeg")
    c, load, mock = api
    payload = upload(c, clip)
    box = [Mock(label="car", score=0.9, box=(0, 0, 40, 40))]
    for frames, mode, expected in (
        (1, "Instant detection", [0, 1, 1, 0]),
        (2, "Balanced", [0, 0, 1, 1]),
        (3, "Stable", [0, 0, 0, 0]),
    ):
        mock.detect.side_effect = [[], box, box, []]
        url = start(c, {**payload, "confirmation_frames": frames})
        assert wait(c, url)["state"] == "COMPLETED"
        result = c.get(url + "/results").json()
        assert result["stabilization_mode"] == mode
        assert result["confirmation_frames"] == frames
        assert [r["occupied"] for r in result["observations"]] == expected
        for index, occupied in enumerate(expected):
            details = c.get(url + f"/diagnostics/{2 * index}").json()
            assert details["stabilization_mode"] == mode
            assert details["confirmation_frames"] == frames
            space = details["regions"][0]
            assert (space["raw"] == "OCCUPIED") == (index in (1, 2))
            assert (space["final"] == "OCCUPIED") == occupied
    load.assert_called_once()


def test_cancel_and_failure(api, clip):
    pytest.importorskip("imageio_ffmpeg")
    c, _, mock = api
    pause = Event()
    entered = Event()

    def slow(_):
        entered.set()
        pause.wait(5)
        return []

    mock.detect.side_effect = slow
    data = upload(c, clip)

    def analyze():
        return c.post(
            "/api/v1/analyze/image",
            files={
                "image": (
                    "frame.png",
                    cv2.imencode(".png", np.zeros((64, 96, 3), np.uint8))[1].tobytes(),
                    "image/png",
                )
            },
            data={"rois": data["rois"]},
        )

    url = start(c, data)
    assert entered.wait(5)
    conflict = analyze()
    assert conflict.status_code == 409
    assert conflict.headers["X-Vision-Owner"] == "video"
    assert "Video Analysis" in conflict.json()["detail"]
    assert c.post(URL, json=data).status_code == 409
    assert c.get(url + "/results").status_code == 409
    assert c.delete(url).status_code == 202
    assert analyze().status_code == 409
    pause.set()
    assert wait(c, url)["state"] == "CANCELLED"
    assert analyze().status_code == 200
    mock.detect.side_effect = RuntimeError("detector")
    assert wait(c, start(c, data))["state"] == "FAILED"
    mock.detect.side_effect = None
    assert analyze().status_code == 200
    assert not list(c.app.state.video_analysis.root.glob("*.mp4"))
