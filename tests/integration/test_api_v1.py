"""HTTP tests with migrated, temporary, synthetic demo data."""

import subprocess
import sys

import httpx
import pytest
from scripts.demo_api import initialize

from parkvision.storage.errors import StorageConflictError, StorageConsistencyError
from parkvision_api.config import Settings
from parkvision_api.dependencies import get_repository
from parkvision_api.main import create_app

CAM = "/api/v1/cameras/CAM-01"


@pytest.fixture
def anyio_backend():
    return "asyncio"


pytestmark = pytest.mark.anyio


@pytest.fixture
def app(tmp_path):
    path = tmp_path / "demo.sqlite3"
    initialize(path)
    with pytest.raises(FileExistsError):
        initialize(path)
    return create_app(Settings(_env_file=None, database_path=path))


@pytest.fixture
async def api(app):
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
            base_url="http://test",
        ) as client,
    ):
        yield client


async def test_configuration_and_readiness(api):
    assert (await api.get("/api/v1/health/ready")).json() == {"status": "ready"}
    cameras = (await api.get("/api/v1/cameras")).json()
    assert [c["id"] for c in cameras] == ["CAM-01", "CAM-02"]
    assert (await api.get(CAM)).json() == cameras[0]
    assert [s["roi_id"] for s in (await api.get(CAM + "/spaces")).json()] == [
        "A01",
        "A02",
        "A03",
    ]


async def test_unmigrated_database(tmp_path):
    app = create_app(Settings(_env_file=None, database_path=tmp_path / "blank.db"))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/api/v1/health/ready")).status_code == 503
        assert (await client.get("/api/v1/cameras")).status_code == 503


async def test_last_saved(api):
    response = await api.get(CAM + "/occupancy")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    data = response.json()
    assert data["timestamp"] == "2026-01-01T10:00:00Z"
    assert data["source"] == "last_saved" and data["is_stale"] is None
    assert not {"camera_status", "heartbeat", "worker_status"}.intersection(data)
    assert data["pipeline_version"] == "synthetic-v1"
    assert (data["occupied_count"], data["known_count"], data["unknown_count"]) == (
        1,
        2,
        1,
    )
    assert data["occupancy_ratio"] == 0.5
    assert {v["status"] for v in data["states"].values()} == {
        "FREE",
        "OCCUPIED",
        "UNKNOWN",
    }
    empty = await api.get("/api/v1/cameras/CAM-02/occupancy")
    assert empty.status_code == 204 and not empty.content
    assert (await api.get("/api/v1/cameras/CAM-02/history")).json()["items"] == []


async def test_history(api):
    url = CAM + "/history"
    page = (await api.get(url, params={"offset": 1, "limit": 1})).json()
    assert page["offset"] == 1 and page["limit"] == 1
    assert len(page["items"]) == 1
    assert page["items"][0]["timestamp"] == "2026-01-01T09:00:00Z"
    params = {"start": "2026-01-01T09:00:00+01:00", "end": "2026-01-01T09:00:00Z"}
    items = (await api.get(url, params=params)).json()["items"]
    assert len(items) == 1 and items[0]["occupancy_ratio"] is None
    for invalid in (
        {"start": "2026-01-01T00:00:00"},
        {"limit": 501},
        {"offset": -1},
        {"start": params["end"], "end": params["start"]},
    ):
        assert (await api.get(url, params=invalid)).status_code == 422


async def test_error_mapping(api, app):
    for suffix in ("", "/spaces", "/history", "/occupancy"):
        assert (await api.get("/api/v1/cameras/absent" + suffix)).status_code == 404
    for error, code in (
        (StorageConflictError, 409),
        (StorageConsistencyError, 500),
        (RuntimeError, 500),
    ):

        def fail(exc=error):
            raise exc("private diagnostic")

        app.dependency_overrides[get_repository] = fail
        result = await api.get(CAM)
        assert result.status_code == code
        assert "private diagnostic" not in result.text
        assert result.json()["detail"]


async def test_swagger(api):
    assert (await api.get("/docs")).status_code == 200
    paths = (await api.get("/openapi.json")).json()["paths"]
    for suffix in (
        "/health/ready",
        "/cameras",
        "/cameras/{id}",
        "/cameras/{id}/spaces",
        "/cameras/{id}/occupancy",
        "/cameras/{id}/history",
    ):
        responses = paths["/api/v1" + suffix]["get"]["responses"]
        assert responses["200"]["content"]["application/json"]["schema"]
        assert "503" in responses
    assert "204" in paths["/api/v1/cameras/{id}/occupancy"]["get"]["responses"]


def test_no_vision_imports():
    subprocess.run(
        [
            sys.executable,
            "-c",
            """
import sys
class BlockVision:
    def find_spec(self, name, *args):
        blocked = {'numpy','cv2','torch','torchvision','ultralytics','shapely'}
        if name.split('.')[0] in blocked or name.startswith('parkvision.models'):
            raise AssertionError(name)
sys.meta_path.insert(0, BlockVision())
from parkvision_api.main import app
app.openapi()
""",
        ],
        check=True,
    )
