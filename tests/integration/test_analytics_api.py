"""Phase 5 HTTP tests on the isolated Swagger fixture."""

import httpx
import pytest
from scripts.demo_api import initialize

from parkvision.storage.repositories import ParkingRepository
from parkvision_api.config import Settings
from parkvision_api.main import create_app

pytestmark = pytest.mark.anyio
URL = "/api/v1/cameras/CAM-01/analytics"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client(tmp_path):
    path = tmp_path / "demo.db"
    initialize(path)
    app = create_app(Settings(_env_file=None, database_path=path))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as api,
    ):
        yield api, ParkingRepository(app.state.engine)


async def test_demo(client):
    api, _ = client
    data = (await api.get(URL, params={"high_threshold": 0.5})).json()
    assert [b["high_occupancy"] for b in data["periods"]] == [None, False, True]
    stats = data["summary"]
    assert stats["average_occupancy"] == pytest.approx(5 / 12)
    assert stats["minimum"] == pytest.approx(1 / 3)
    assert stats["maximum"] == 0.5
    assert stats["coverage"] == pytest.approx(2 / 3)
    daily = (await api.get(URL, params={"granularity": "day"})).json()
    assert daily["summary"] == stats
    assert daily["periods"][0]["bucket_start"] == "2026-01-01T00:00:00Z"
    assert daily["periods"][0]["high_occupancy"] is False
    paths = (await api.get("/openapi.json")).json()["paths"]
    assert "/api/v1/cameras/{id}/analytics" in paths and "/api/v1/overview" in paths


async def test_empty_and_validation(client):
    api, _ = client
    for url in (URL + "?start=2026-01-02T00:00:00Z", URL.replace("01", "02")):
        data = (await api.get(url)).json()
        assert data["periods"] == []
        assert data["summary"]["coverage"] is None
        assert data["summary"]["average_occupancy"] is None
    assert (await api.get(URL.replace("01", "03"))).status_code == 404
    for params in (
        {"granularity": "week"},
        {"high_threshold": 1.2},
        {"start": "2026-01-01"},
        {"start": "2026-01-02T00:00Z", "end": "2026-01-01T00:00Z"},
    ):
        assert (await api.get(URL, params=params)).status_code == 422


async def test_overview(client):
    api, repo = client
    repo.save_space("CAM-02", "A01", [[0, 0], [0, 1], [1, 1]])
    data = (await api.get("/api/v1/overview")).json()
    assert data["source"] == "last_saved" and data["is_stale"] is None
    assert data["camera_count"] == 2
    assert data["totals"] == dict(
        active_spaces=4,
        occupied=1,
        free=1,
        unknown=1,
        unobserved=1,
        occupancy_ratio=0.5,
    )
    assert data["cameras"][1]["timestamp"] is None
    repo.set_space_active("CAM-01", "A01", False)
    assert (await api.get("/api/v1/overview")).json()["totals"]["occupancy_ratio"] == 0
    repo.delete_camera("CAM-01")
    totals = (await api.get("/api/v1/overview")).json()["totals"]
    assert totals["active_spaces"] == 1 and totals["occupancy_ratio"] is None
    assert (await api.get(URL)).json()["summary"]["snapshot_count"] == 3
