from parkvision_api.config import Settings


def test_environment_configuration(monkeypatch):
    monkeypatch.setenv("PARKVISION_CORS_ORIGINS", '["http://localhost:4000"]')
    monkeypatch.setenv("PARKVISION_LOG_LEVEL", "DEBUG")
    settings = Settings(_env_file=None)
    assert settings.cors_origins == ["http://localhost:4000"]
    assert settings.log_level == "DEBUG"
