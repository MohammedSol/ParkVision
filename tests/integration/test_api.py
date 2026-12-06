from contextlib import asynccontextmanager

import httpx
import pytest

from parkvision_api.config import Settings
from parkvision_api.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@asynccontextmanager
async def api_client(settings):
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client,
    ):
        yield client


@pytest.fixture
async def client():
    async with api_client(Settings(_env_file=None)) as test_client:
        yield test_client


async def test_root(client):
    response = await client.get("/")
    assert response.status_code == 200
    assert response.json() == {"service": "parkvision-api", "version": "0.1.0"}


async def test_health(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "service": "parkvision-api",
        "version": "0.1.0",
    }


async def test_configured_cors():
    origin = "http://localhost:4000"
    async with api_client(Settings(cors_origins=[origin], _env_file=None)) as client:
        allowed = await client.get("/health", headers={"Origin": origin})
        denied = await client.get(
            "/health", headers={"Origin": "http://localhost:4001"}
        )
    assert allowed.headers["access-control-allow-origin"] == origin
    assert "access-control-allow-origin" not in denied.headers
