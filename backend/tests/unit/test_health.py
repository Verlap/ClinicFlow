from fastapi import FastAPI
from httpx import AsyncClient

from app import __version__


async def test_health_returns_ok_with_version_and_environment(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "environment": "test"}


async def test_health_does_not_include_database_field_without_db_query(
    client: AsyncClient,
) -> None:
    response = await client.get("/api/v1/health")

    assert "database" not in response.json()


async def test_health_is_mounted_under_configured_prefix(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 404


async def test_cors_preflight_allows_configured_origin(client: AsyncClient) -> None:
    response = await client.options(
        "/api/v1/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "Content-Type",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "access-control-allow-credentials" not in response.headers
    allow_methods_header = response.headers["access-control-allow-methods"]
    allowed_methods = {method.strip() for method in allow_methods_header.split(",")}
    assert allowed_methods == {"GET", "POST", "PUT", "PATCH", "OPTIONS"}


async def test_cors_preflight_rejects_unknown_origin(client: AsyncClient) -> None:
    response = await client.options(
        "/api/v1/health",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"},
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers


def test_openapi_documents_health_endpoint(app: FastAPI) -> None:
    schema = app.openapi()

    assert schema["info"]["title"] == "ClinicFlow API"
    assert schema["info"]["version"] == __version__
    operation = schema["paths"]["/api/v1/health"]["get"]
    assert operation["summary"] == "Health check"
    assert operation["description"]
    health_schema = schema["components"]["schemas"]["HealthResponse"]
    assert health_schema["examples"] == [
        {"status": "ok", "version": "0.1.0", "environment": "production"},
    ]
