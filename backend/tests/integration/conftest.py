"""Fixtures for integration tests against a real PostgreSQL (``TEST_DATABASE_URL``).

- Every test under ``tests/integration/`` is marked ``integration`` automatically, so
  ``pytest -m "not integration"`` runs only the unit tests.
- Without ``TEST_DATABASE_URL`` the tests are skipped with an explicit reason.
- Migrations run once per session (``downgrade base`` + ``upgrade head``, so the schema
  always comes from Alembic, never from ``create_all``).
- Tables are truncated before each test.
- ``api_client`` calls the app with ``get_session`` overridden: each request gets its own
  session from the test database, exactly like production (needed by concurrency tests).
  ``get_clock`` is overridden with ``FixedClock(INTEGRATION_NOW)`` (fixture ``clock``).
- Raw SQL helpers to insert rows live in ``tests/integration/helpers.py``.
"""

import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker
from sqlalchemy.ext.asyncio import create_async_engine as sa_create_async_engine
from sqlalchemy.pool import NullPool

from app.shared.config import Settings
from app.shared.infrastructure.db import create_session_factory, get_session
from app.shared.presentation.dependencies import get_clock
from tests.unit.fakes import FixedClock

# Fixed "now" of the API in integration tests: Monday 2030-01-07 12:00 UTC (07:00 in
# America/Bogota). Far in the future so rows created relative to it never become past.
INTEGRATION_NOW = datetime(2030, 1, 7, 12, 0, tzinfo=UTC)

BACKEND_DIR = Path(__file__).resolve().parents[2]
_INTEGRATION_DIR = Path(__file__).resolve().parent
_TABLES = "appointments, provider_working_blocks, providers"


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if _INTEGRATION_DIR in Path(str(item.path)).resolve().parents:
            item.add_marker(pytest.mark.integration)


def alembic_config(database_url: str) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.attributes["database_url"] = database_url
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def database_url() -> str:
    # Environment first (CI), then a developer's backend/.env through Settings.
    url = os.environ.get("TEST_DATABASE_URL") or Settings().TEST_DATABASE_URL
    if not url:
        pytest.skip("TEST_DATABASE_URL no está definida: se omiten las pruebas de integración.")
    return url


@pytest.fixture(scope="session")
def migrated_database(database_url: str) -> str:
    """Apply the Alembic migrations from scratch once per test session."""
    config = alembic_config(database_url)
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    return database_url


@pytest.fixture
async def engine(migrated_database: str) -> AsyncIterator[AsyncEngine]:
    """Engine bound to the test's event loop; tables are emptied before the test."""
    test_engine = sa_create_async_engine(migrated_database, poolclass=NullPool)
    async with test_engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {_TABLES} CASCADE"))
    yield test_engine
    await test_engine.dispose()


@pytest.fixture
def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return create_session_factory(engine)


@pytest.fixture
async def db_session(
    session_factory: async_sessionmaker[AsyncSession],
) -> AsyncIterator[AsyncSession]:
    """A session for repository-level tests. Uncommitted work is rolled back at the end."""
    async with session_factory() as session:
        yield session
        await session.rollback()


@pytest.fixture
def clock() -> FixedClock:
    """The clock the API uses in integration tests (override of ``get_clock``)."""
    return FixedClock(INTEGRATION_NOW)


@pytest.fixture
def integration_app(
    app: FastAPI, session_factory: async_sessionmaker[AsyncSession], clock: FixedClock
) -> FastAPI:
    async def _test_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_session] = _test_session
    app.dependency_overrides[get_clock] = lambda: clock
    return app


@pytest.fixture
async def api_client(integration_app: FastAPI) -> AsyncIterator[AsyncClient]:
    # raise_app_exceptions=False: unhandled errors become the 500 response clients see.
    transport = ASGITransport(app=integration_app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client
