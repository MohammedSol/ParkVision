from pathlib import Path

import pytest
from pydantic import ValidationError

from parkvision_api.config import Settings


def test_environment_configuration(monkeypatch):
    monkeypatch.setenv("PARKVISION_CORS_ORIGINS", '["http://localhost:4000"]')
    monkeypatch.setenv("PARKVISION_LOG_LEVEL", "DEBUG")
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["http://localhost:4000"]
    assert settings.log_level == "DEBUG"


def test_backend_configuration(monkeypatch):
    monkeypatch.setenv("PARKVISION_DATABASE_PATH", "custom.sqlite3")
    monkeypatch.setenv("PARKVISION_FRAMES_DIR", "frames")
    monkeypatch.setenv("PARKVISION_WORKER_STALE_AFTER_SECONDS", "45")
    settings = Settings(_env_file=None)
    assert settings.database_path == Path("custom.sqlite3")
    assert settings.frames_dir == Path("frames")
    assert settings.worker_stale_after_seconds == 45


@pytest.mark.parametrize("seconds", ["0", "-1"])
def test_invalid_worker_timeout(monkeypatch, seconds):
    monkeypatch.setenv("PARKVISION_WORKER_STALE_AFTER_SECONDS", seconds)
    with pytest.raises(ValidationError, match="worker_stale_after_seconds"):
        Settings(_env_file=None)
