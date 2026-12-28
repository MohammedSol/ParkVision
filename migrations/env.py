"""Alembic entry point using the same SQLite settings as the backend."""

from alembic import context

from parkvision.storage.database import create_sqlite_engine
from parkvision.storage.models import Base, UTCDateTime
from parkvision_api.config import Settings


def render_item(kind, obj, autogen_context):
    if kind == "type" and isinstance(obj, UTCDateTime):
        return "sa.DateTime()"
    return False


if context.is_offline_mode():
    context.configure(
        url="sqlite://", target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_sqlite_engine(Settings().database_path)
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=Base.metadata,
                render_item=render_item,
                render_as_batch=True,
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
