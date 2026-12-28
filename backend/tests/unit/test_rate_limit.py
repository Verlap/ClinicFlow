from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from app.main import create_app
from app.shared.config import get_settings
from app.shared.presentation.rate_limit import (
    RATE_LIMITED_MESSAGE,
    SlidingWindowLimiter,
    client_key,
)

HEALTH = "/api/v1/health"
APPOINTMENTS = "/api/v1/appointments"


class FakeTimer:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_limiter_rejects_past_the_limit_and_frees_hits_as_the_window_slides() -> None:
    timer = FakeTimer()
    limiter = SlidingWindowLimiter(2, timer=timer)

    assert limiter.hit("a") is None
    timer.now += 20
    assert limiter.hit("a") is None
    assert limiter.hit("a") == 40  # until the first hit is 60 s old
    assert limiter.hit("b") is None  # other clients are unaffected

    timer.now += 40
    assert limiter.hit("a") is None  # rejected hits did not extend the wait
    assert limiter.hit("a") == 20


def test_limiter_forgets_the_least_recent_key_when_full() -> None:
    limiter = SlidingWindowLimiter(1, max_keys=2, timer=FakeTimer())
    for key in ("a", "b", "c"):
        assert limiter.hit(key) is None

    assert limiter.hit("c") is not None
    assert limiter.hit("b") is not None
    assert limiter.hit("a") is None  # evicted by "c"


@pytest.mark.parametrize(
    ("ip_header", "header_value", "expected"),
    [
        (None, "203.0.113.9", "10.0.0.1"),  # not behind a proxy: the header is not trusted
        ("X-Real-IP", "203.0.113.9", "203.0.113.9"),
        ("X-Real-IP", None, "10.0.0.1"),
        ("X-Real-IP", "2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("X-Real-IP", "::ffff:203.0.113.9", "203.0.113.9"),
        ("X-Real-IP", "not an ip", "unknown"),
    ],
)
def test_client_key(ip_header: str | None, header_value: str | None, expected: str) -> None:
    headers = [] if header_value is None else [(b"x-real-ip", header_value.encode())]
    scope = {"type": "http", "client": ("10.0.0.1", 1234), "headers": headers}

    assert client_key(scope, ip_header) == expected


@pytest.fixture
def limited_app(monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://user:pass@127.0.0.1:1/none")
    monkeypatch.setenv("CORS_ORIGINS", '["http://localhost:5173"]')
    monkeypatch.setenv("RATE_LIMIT_READS_PER_MINUTE", "3")
    monkeypatch.setenv("RATE_LIMIT_WRITES_PER_MINUTE", "1")
    get_settings.cache_clear()
    return create_app()


@pytest.fixture
async def limited_client(limited_app: FastAPI) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=limited_app),
        base_url="http://testserver",
        headers={"X-Real-IP": "203.0.113.9", "Origin": "http://localhost:5173"},
    ) as client:
        yield client


async def test_429_uses_the_error_format_and_is_readable_by_the_browser(
    limited_client: AsyncClient,
) -> None:
    for _ in range(3):
        assert (await limited_client.get(HEALTH)).status_code == 200

    response = await limited_client.get(HEALTH)

    assert response.status_code == 429
    assert response.json() == {
        "error": {"code": "rate_limited", "message": RATE_LIMITED_MESSAGE, "details": []}
    }
    assert 1 <= int(response.headers["retry-after"]) <= 60
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


async def test_reads_writes_and_clients_are_counted_separately(
    limited_client: AsyncClient,
) -> None:
    # An invalid body is rejected before touching the database, but still counts.
    assert (await limited_client.post(APPOINTMENTS, json={})).status_code == 422
    assert (await limited_client.post(APPOINTMENTS, json={})).status_code == 429

    assert (await limited_client.get(HEALTH)).status_code == 200
    other = await limited_client.post(APPOINTMENTS, json={}, headers={"X-Real-IP": "203.0.113.10"})
    assert other.status_code == 422


async def test_cors_preflights_do_not_count(limited_client: AsyncClient) -> None:
    for _ in range(5):
        preflight = await limited_client.options(
            APPOINTMENTS, headers={"Access-Control-Request-Method": "POST"}
        )
        assert preflight.status_code == 200

    assert (await limited_client.get(HEALTH)).status_code == 200


def test_openapi_documents_the_429_and_the_demo_warning(app: FastAPI) -> None:
    schema = app.openapi()

    assert "do not enter real" in schema["info"]["description"]
    for path in schema["paths"].values():
        for operation in path.values():
            assert "429" in operation["responses"]
