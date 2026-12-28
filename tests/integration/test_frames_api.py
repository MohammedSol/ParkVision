"""End-to-end JPEG delivery with independent API and mock worker engines."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from io import BytesIO
from threading import Event

import httpx
import pytest
from PIL import Image
from scripts.demo_api import initialize

from parkvision.inference.providers import MockProvider
from parkvision.inference.worker import Worker
from parkvision.storage.database import create_sqlite_engine, session_scope
from parkvision.storage.models import WorkerState
from parkvision.storage.repositories import ParkingRepository
from parkvision_api.config import Settings
from parkvision_api.main import create_app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_frame_api(tmp_path):
    db = tmp_path / "demo.db"
    initialize(db)
    frames = tmp_path / "frames"
    app = create_app(Settings(_env_file=None, database_path=db, frames_dir=frames))
    engine = create_sqlite_engine(db)
    repo = ParkingRepository(engine)
    worker = Worker(
        repo, "CAM-01", MockProvider(), frames_dir=frames, interval=60, heartbeat=60
    )
    ready = Event()
    heartbeat = repo.heartbeat

    def notify(*args):
        heartbeat(*args)
        if worker.last_frame_at:
            ready.set()

    repo.heartbeat = notify
    url = "/api/v1/cameras/CAM-01/frame"
    try:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            schema = (await client.get("/openapi.json")).json()
            responses = schema["paths"]["/api/v1/cameras/{id}/frame"]["get"][
                "responses"
            ]
            assert "image/jpeg" in responses["200"]["content"]
            for code in ("409", "503"):
                error = responses[code]["content"]["application/json"]["schema"]
                assert error["$ref"] == "#/components/schemas/ErrorResponse"
            assert (await client.get(url)).status_code == 204
            assert (await client.get(url.replace("01", "02"))).status_code == 204
            assert (await client.get(url.replace("01", "99"))).status_code == 404
            with ThreadPoolExecutor(max_workers=1) as pool:
                task = pool.submit(worker.run)
                try:
                    assert ready.wait(5)
                    result = await client.get(url)
                    assert result.status_code == 200, result.text[:150]
                    data = (await client.get(url.replace("frame", "occupancy"))).json()
                    assert result.headers["content-type"] == "image/jpeg"
                    assert "no-store" in result.headers["cache-control"]
                    assert int(result.headers["x-snapshot-id"]) == data["id"]
                    assert result.headers["x-frame-timestamp"] == data["timestamp"]
                    assert (
                        result.headers["x-pipeline-version"]
                        == data["pipeline_version"]
                        == "mock-v1"
                    )
                    assert result.headers["x-frame-synthetic"] == "true"
                    with Image.open(BytesIO(result.content)) as im:
                        im.load()
                        assert im.format == "JPEG"
                    # The worker is sleeping and its last heartbeat is still valid.
                    repo.delete_camera("CAM-01")
                    assert (await client.get(url)).status_code == 409
                    for endpoint in ("occupancy", "status"):
                        saved = (
                            await client.get(url.replace("frame", endpoint))
                        ).json()
                        assert saved["is_stale"] is True
                    overview = (await client.get("/api/v1/overview")).json()
                    assert overview["cameras"][0]["is_stale"] is True
                    repo.update_camera("CAM-01", enabled=True)
                    with session_scope(engine) as session:
                        row = session.get(WorkerState, "CAM-01")
                        row.last_heartbeat = datetime.now(UTC) - timedelta(minutes=2)
                    assert (await client.get(url)).status_code == 409
                finally:
                    worker.stop()
                assert task.result(timeout=5) == 0
            stopped = await client.get(url)
            assert (
                stopped.status_code == 409
                and "no-store" in stopped.headers["cache-control"]
            )
            assert (await client.get(url.replace("frame", "status"))).json()["is_stale"]
            path = next(frames.glob("*.jpg"))
            prev = repo.latest("CAM-01")
            next_frame = MockProvider().predict(
                "CAM-01", tuple(prev.snapshot.states), datetime.now(UTC)
            )
            repo.save_snapshot(next_frame, "mock-v1")
            conflict = await client.get(url)
            assert conflict.status_code == 409
            assert "does not match" in conflict.json()["detail"]
            path.write_bytes(b"invalid")
            assert (await client.get(url)).status_code == 503
    finally:
        engine.dispose()
