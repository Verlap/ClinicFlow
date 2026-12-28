"""Shared pytest fixtures for unit and integration tests."""

from collections.abc import AsyncIterator, Iterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.shared.config import get_settings


@pytest.fixture(autouse=True)
def _test_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Run every test with ``APP_ENV=test``, no rate limits and a fresh settings cache.

    Environment variables take precedence over a developer's local ``.env`` file, and
    clearing the cache before and after keeps ``monkeypatch.setenv`` changes isolated.
    """
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("RATE_LIMIT_READS_PER_MINUTE", "0")
    monkeypatch.setenv("RATE_LIMIT_WRITES_PER_MINUTE", "0")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def app() -> FastAPI:
    """A new application instance built from the current (test) settings."""
    return create_app()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    """HTTP client that calls the ASGI app in-process (no network, no running server)."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as http_client:
        yield http_client
