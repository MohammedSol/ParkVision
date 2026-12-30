"""Exercise the same supervisor as the local vision API with an isolated database."""

import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from ipaddress import ip_network
from threading import Thread
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from scripts.demo_api import migrate_new

from parkvision_api.config import Settings
from parkvision_api.main import create_app
from parkvision_api.services import camera_stream

ROOT = "/api/v1/sources"
CAM = "/api/v1/cameras/lot"
KEY = {"X-Management-Key": "a" * 40}
DOC = {
    "camera_id": "lot",
    "resolution": {"width": 96, "height": 64},
    "rois": [{"id": "A", "points": [[1, 1], [41, 1], [41, 41], [1, 41]]}],
}
IMAGE = np.zeros((64, 96, 3), dtype=np.uint8)


@pytest.fixture
def api(tmp_path, monkeypatch):
    detector = Mock()
    detector.detect.return_value = []
    monkeypatch.setattr(
        "parkvision.inference.image_analysis._load_detector",
        Mock(return_value=detector),
    )
    path = tmp_path / "db.sqlite"
    migrate_new(path)
    settings = Settings(
        _env_file=None,
        database_path=path,
        frames_dir=tmp_path / "frames",
        management_key=KEY["X-Management-Key"],
        camera_management_enabled=True,
        video_analysis_enabled=True,
        image_analysis_enabled=True,
        camera_urls=[],
    )
    with TestClient(create_app(settings), headers=KEY) as c:
        yield c, settings


def until(fn):
    end = time.monotonic() + 12
    while time.monotonic() < end:
        if fn():
            return
        time.sleep(0.05)
    pytest.fail("worker timeout")


def save(c, probe, **kwargs):
    tested = c.post(ROOT + "/test", json=probe)
    assert tested.status_code == 200, tested.text[:100]
    assert tested.json()["first_frame"].startswith("data:image/jpeg;base64,")
    options = dict(
        name="Demo",
        camera_id="lot",
        ticket=tested.json()["ticket"],
        interval=1,
        confirmation_frames=3,
        loop=False,
        rois=json.dumps(DOC),
    )
    return c.post(ROOT, json=options | kwargs)


def command(c, action):
    return c.post(ROOT + "/lot/" + action, json={}).status_code


def test_phone_reconnect(api, monkeypatch):
    c, settings = api
    jpeg = cv2.imencode(".jpg", IMAGE)[1].tobytes()

    class Feed(BaseHTTPRequestHandler):
        offline = False

        def do_GET(self):
            if self.offline:
                self.send_error(503)
                return
            self.send_response(200)
            self.send_header(
                "Content-Type", "multipart/x-mixed-replace; boundary=frame"
            )
            self.end_headers()
            self.wfile.write(
                b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            )

    with HTTPServer(("127.0.0.1", 0), Feed) as server:
        thread = Thread(target=server.serve_forever)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/video"
            settings.camera_urls = [url]
            monkeypatch.setattr(camera_stream, "LAN", (ip_network("127.0.0.1/32"),))
            assert save(c, dict(kind="phone", camera_url=url)).status_code == 200
            assert command(c, "start") == 202

            def status():
                return c.get(CAM + "/status").json()["camera_status"]

            until(lambda: status() == "ONLINE")
            Feed.offline = True
            until(lambda: status() == "RECONNECTING")
            Feed.offline = False
            until(lambda: status() == "ONLINE")
            assert command(c, "stop") == 202
            until(lambda: not c.get(ROOT).json()["busy"])
        finally:
            server.shutdown()
            thread.join()


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/video",
        "http://169.254.169.254/",
        "http://example.org/video",
        "http://user:password@192.168.0.1/video",
        "http://192.168.0.1/video?token=password",
        "rtsp://192.168.0.1/",
    ],
)
def test_network_denied(api, url):
    c, settings = api
    settings.camera_urls = [url]
    r = c.post(ROOT + "/test", json={"kind": "ip", "camera_url": url})
    assert r.status_code == 403 and url not in r.text


def test_management_guard(api):
    c, _ = api
    assert c.get(ROOT, headers={"X-Management-Key": "wrong"}).status_code == 403
    assert (
        c.post(ROOT, json={}, headers={"Origin": "https://example.org"}).status_code
        == 403
    )
    assert (
        c.post(
            ROOT + "/test",
            json={"kind": "phone", "camera_url": "http://192.168.0.1/video"},
        ).status_code
        == 403
    )
    response = c.post(ROOT + "/test", json={"kind": "invalid", "camera_url": "secret"})
    assert response.status_code == 422 and "secret" not in response.text


def test_replay(api, tmp_path, monkeypatch):
    c, settings = api

    def analyze():
        return c.post(
            "/api/v1/analyze/image",
            files={
                "image": (
                    "lot.jpg",
                    cv2.imencode(".jpg", IMAGE)[1].tobytes(),
                    "image/jpeg",
                )
            },
            data={"rois": json.dumps(DOC)},
        )

    path = tmp_path / "short.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 1, (96, 64))
    writer.write(IMAGE)
    writer.release()
    upload = c.post(
        "/api/v1/analyze/video/preview", files={"video": (path.name, path.read_bytes())}
    ).json()["upload_id"]
    probe = dict(kind="replay", upload_id=upload)
    for invalid in [
        dict(interval=0),
        dict(confirmation_frames=4),
        dict(camera_id="../escape"),
        dict(rois=json.dumps(DOC | {"resolution": {"width": 97, "height": 64}})),
    ]:
        assert save(c, probe, **invalid).status_code == 422
    saved = save(c, probe)
    assert saved.status_code == 200
    assert save(c, probe).status_code == 409
    changed = save(
        c,
        dict(kind="replay", existing="lot"),
        revision=saved.json()["revision"],
        name="Updated",
        loop=True,
    )
    assert changed.status_code == 200
    manager = c.app.state.sources
    with monkeypatch.context() as patch:
        patch.setattr(manager, "_create", Mock(side_effect=RuntimeError("startup")))
        with pytest.raises(RuntimeError, match="startup"):
            command(c, "start")
        assert not c.get(ROOT).json()["busy"]
    with monkeypatch.context() as patch:
        worker = Mock()
        worker.run.side_effect = RuntimeError("worker")
        patch.setattr(manager, "_create", Mock(return_value=worker))
        assert command(c, "start") == 202
        until(lambda: not c.get(ROOT).json()["busy"])
        assert analyze().status_code == 200
    assert command(c, "start") == 202
    try:
        assert command(c, "start") == 409
        conflict = analyze()
        assert conflict.status_code == 409
        assert conflict.headers["X-Vision-Owner"] == "monitoring"
        assert "Live Monitoring" in conflict.json()["detail"]
        assert (
            c.post(
                "/api/v1/analyze/video",
                json=dict(upload_id=upload, rois=json.dumps(DOC), sampling="1"),
            ).status_code
            == 409
        )
        until(lambda: len(c.get(CAM + "/history").json()["items"]) >= 2)
        assert c.get(CAM + "/frame").headers["x-frame-synthetic"] == "false"
        assert command(c, "restart") == 202
        assert analyze().status_code == 409
        until(lambda: len(c.get(CAM + "/history").json()["items"]) >= 3)
    finally:
        assert command(c, "stop") == 202
    until(lambda: not c.get(ROOT).json()["busy"])
    assert analyze().status_code == 200
    with TestClient(create_app(settings), headers=KEY) as reopened:
        assert reopened.get(ROOT).json()["sources"] == [changed.json()]
        assert reopened.get(CAM + "/status").json()["worker_status"] == "STOPPED"


def test_ip_https_auth(api, monkeypatch, tmp_path):
    c, settings = api
    url = "https://192.168.0.20/jpeg"
    settings.camera_urls = [url]
    settings.camera_auth_file = tmp_path / "auth.json"
    settings.camera_auth_file.write_text(json.dumps({url: "Basic private"}))
    read = Mock(return_value=cv2.imencode(".jpg", IMAGE)[1].tobytes())
    monkeypatch.setattr(camera_stream, "read_jpeg", read)
    result = save(c, dict(kind="ip", camera_url=url))
    assert result.status_code == 200
    assert read.call_args.args[2] == {"Authorization": "Basic private"}
    assert url not in result.text and "private" not in c.get(ROOT).text
