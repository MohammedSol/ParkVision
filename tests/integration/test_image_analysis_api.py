import base64
import json
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event
from unittest.mock import Mock

from fastapi.testclient import TestClient
from PIL import Image
from scripts.demo_api import initialize

from parkvision_api.config import Settings
from parkvision_api.main import create_app

URL = "/api/v1/analyze/image"
DOC = {
    "camera_id": "CAM-01",
    "resolution": {"width": 80, "height": 60},
    "rois": [{"id": "A01", "points": [[10, 10], [50, 10], [50, 40], [10, 40]]}],
}


def test_multipart(tmp_path, monkeypatch):
    db = tmp_path / "demo.db"
    initialize(db)
    before = db.read_bytes()
    detector = Mock()
    detector.detect.return_value = []
    load = Mock(return_value=detector)
    monkeypatch.setattr("parkvision.inference.image_analysis._load_detector", load)
    app = create_app(Settings(database_path=db, image_analysis_enabled=True))
    buffer = BytesIO()
    Image.new("RGB", (80, 60)).save(buffer, "PNG")
    png = buffer.getvalue()
    with TestClient(app) as client:

        def post(content=png, mime="image/png", doc=DOC):
            return client.post(
                URL,
                files={"image": ("test.png", content, mime)},
                data={"rois": json.dumps(doc)},
            )

        assert post(mime="image/gif").status_code == 415
        assert post(b"broken").status_code == 422
        assert post(doc={}).status_code == 422
        assert post(doc={**DOC, "rois": []}).status_code == 422
        assert (
            post(doc={**DOC, "resolution": {"width": 79, "height": 60}}).status_code
            == 422
        )
        assert post(b"x" * (10 * 1024 * 1024 + 1)).status_code == 413
        assert (
            client.post(URL, headers={"content-length": "12000000"}).status_code == 413
        )
        load.assert_not_called()
        entered, resume = Event(), Event()

        def hold(*args):
            entered.set()
            resume.wait(10)
            raise ValueError("validation failed")

        with monkeypatch.context() as patch, ThreadPoolExecutor(1) as pool:
            service = client.app.state.image_analysis
            patch.setattr(service, "analyze", hold)
            first = pool.submit(post)
            try:
                assert entered.wait(5)
                second = post()
                assert second.status_code == 503
                assert second.headers["X-Vision-Owner"] == "image"
                assert service.compute.status() == (True, None)
            finally:
                resume.set()
            assert first.result().status_code == 422
            assert service.compute.status() == (False, None)
        with monkeypatch.context() as patch:
            for failure, status in [(OSError(), 503), (RuntimeError(), 500)]:
                patch.setattr(service, "analyze", Mock(side_effect=failure))
                response = post()
                assert response.status_code == status
                assert "X-Vision-Owner" not in response.headers
                assert service.compute.status() == (False, None)
        for _ in range(2):
            response = post()
            assert response.status_code == 200, response.text[:200]
            data = response.json()
            assert data["free_count"] == data["total_count"] == 1
            jpeg = base64.b64decode(
                data["annotated_image"].split(",")[1], validate=True
            )
            assert Image.open(BytesIO(jpeg)).format == "JPEG"
        load.assert_called_once()
    detector.close.assert_called_once()
    assert before == db.read_bytes()
    with TestClient(
        create_app(Settings(database_path=db, image_analysis_enabled=False))
    ) as client:
        assert post().status_code == 503
