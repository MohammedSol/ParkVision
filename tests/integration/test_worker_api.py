"""Real SQLite WAL concurrency between separate worker and HTTP engines."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import httpx
import pytest
from scripts.demo_api import initialize
from sqlalchemy import event, select

from parkvision.inference.contracts import CameraStatus, WorkerStatus
from parkvision.inference.providers import MockProvider
from parkvision.inference.worker import Worker
from parkvision.storage.database import create_sqlite_engine, session_scope
from parkvision.storage.models import OccupancyAggregate, WorkerState
from parkvision.storage.repositories import ParkingRepository
from parkvision_api.config import Settings
from parkvision_api.main import create_app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_independent_worker_and_api(tmp_path):
    path = tmp_path / "demo.db"
    initialize(path)
    app = create_app(Settings(_env_file=None, database_path=path))
    engine = create_sqlite_engine(path)
    repo = ParkingRepository(engine)
    writing, release, ready, beat = Event(), Event(), Event(), Event()
    resume = Event()
    worker = Worker(repo, "CAM-01", MockProvider(), interval=0.05, heartbeat=0.02)
    original = repo.heartbeat

    def notify(*args):
        original(*args)
        if worker.provider.step >= 2:
            if ready.is_set():
                beat.set()
                assert resume.wait(5)
            ready.set()

    repo.heartbeat = notify

    @event.listens_for(engine, "after_cursor_execute")
    def pause_first_capture(conn, cursor, statement, parameters, context, many):
        if (
            statement.startswith("INSERT INTO occupancy_snapshots")
            and not writing.is_set()
        ):
            writing.set()
            assert release.wait(5)

    url = "/api/v1/cameras/CAM-01"
    try:
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):

            async def read(suffix):
                response = await client.get(url + suffix)
                assert response.status_code == 200
                return response.json()

            assert (await read("/status"))["worker_status"] is None
            assert (
                url.replace("CAM-01", "{id}") + "/status"
                in (await client.get("/openapi.json")).json()["paths"]
            )
            assert (
                await client.get("/api/v1/cameras/absent/status")
            ).status_code == 404
            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(worker.run)
                try:
                    assert writing.wait(5)
                    assert (await read("/occupancy"))[
                        "pipeline_version"
                    ] == "synthetic-v1"
                    assert len((await read("/history"))["items"]) == 3
                    release.set()
                    assert beat.wait(5)
                    current = await read("/status")
                    assert current["is_stale"] is False
                    assert (await read("/occupancy"))["is_stale"] is False
                    assert (await client.get("/api/v1/overview")).json()[
                        "is_stale"
                    ] is False
                    assert current["worker_status"] == "RUNNING"
                    assert current["camera_status"] == "ONLINE"
                    assert current["heartbeat_stale"] is False
                    assert current["pipeline_version"] == "mock-v1"
                    assert (await read("/occupancy"))["source"] == "last_saved"
                finally:
                    release.set()
                    worker.stop()
                    resume.set()
                assert future.result(timeout=5) == 0
            status = await read("/status")
            assert status["worker_status"] == "STOPPED"
            assert status["camera_status"] == "OFFLINE"
            assert status["is_stale"] is True
            assert (await read("/occupancy"))["is_stale"] is True
            assert (await client.get("/api/v1/overview")).json()["is_stale"] is True
            with session_scope(engine) as session:
                state = session.get(WorkerState, "CAM-01")
                state.status = WorkerStatus.RUNNING
                state.camera_status = CameraStatus.ONLINE
                state.last_heartbeat = datetime.now(UTC) - timedelta(minutes=5)
            expired = await read("/status")
            assert expired["worker_status"] == "RUNNING"
            assert expired["heartbeat_stale"] is True
            assert expired["is_stale"] is True
            assert (await read("/occupancy"))["is_stale"] is True
            items = (await read("/history"))["items"]
            assert len(items) == 3 + worker.provider.step
            assert (await read("/analytics"))["summary"]["snapshot_count"] == len(items)
            with session_scope(engine) as session:
                daily = session.scalars(
                    select(OccupancyAggregate).where(
                        OccupancyAggregate.granularity == "day"
                    )
                )
                assert (
                    sum(row.sample_count for row in daily) == 2 + worker.provider.step
                )
    finally:
        engine.dispose()
