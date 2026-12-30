from importlib.metadata import version
from pathlib import Path
from typing import Literal

from pydantic import PositiveInt, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PARKVISION_", env_file=".env", extra="ignore"
    )

    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    database_path: Path = Path(".local/parkvision.sqlite3")
    frames_dir: Path = Path(".local/frames")
    worker_stale_after_seconds: PositiveInt = 30
    camera_management_enabled: bool = False
    management_key: SecretStr | None = None
    camera_urls: list[str] = []
    camera_auth_file: Path | None = None
    video_analysis_enabled: bool = False
    video_max_mb: PositiveInt = 100
    video_max_seconds: PositiveInt = 120
    video_ttl_seconds: PositiveInt = 1800
    image_analysis_enabled: bool = False
    image_analysis_config: Path = Path("configs/models.yaml")

    @property
    def version(self) -> str:
        return version("parkvision")
