from importlib import import_module


def test_installed_packages():
    for name in ("parkvision", "parkvision_api.main", "sqlalchemy", "alembic"):
        import_module(name)
