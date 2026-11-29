"""Alembic environment: async migrations over the same psycopg driver as the app.

The URL comes from ``config.attributes["database_url"]`` when a caller (the integration
tests) passes one, otherwise from ``Settings.DATABASE_URL``. The ORM models of every
context are imported so ``--autogenerate`` and ``alembic check`` see the whole schema.
"""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

import app.contexts.providers.infrastructure.models
import app.contexts.scheduling.infrastructure.models  # noqa: F401 - registers the tables
from app.shared.config import get_settings
from app.shared.infrastructure.db import Base, create_engine

config = context.config

if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _database_url() -> str:
    url = config.attributes.get("database_url")
    return str(url) if url else get_settings().DATABASE_URL


def run_migrations_offline() -> None:
    """Emit SQL to stdout (``alembic upgrade head --sql``) without a connection."""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _run_sync_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    settings = get_settings()
    engine = create_engine(
        _database_url(), disable_prepared_statements=settings.DB_DISABLE_PREPARED_STATEMENTS
    )
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_run_sync_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
