from importlib import import_module


def test_installed_packages():
    for name in ("smartpark", "smartpark_api.main", "sqlalchemy", "alembic"):
        import_module(name)
