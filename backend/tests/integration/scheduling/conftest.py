"""Fixtures and builders shared by the ``scheduling`` integration tests.

Providers are created with raw SQL (``insert_provider``) so these tests depend on the
``providers`` context only through ``ProvidersProviderGateway``, the adapter under test.
"""

from datetime import datetime
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.integration.helpers import insert_provider

BOGOTA = ZoneInfo("America/Bogota")  # UTC-5 all year
APPOINTMENTS_URL = "/api/v1/appointments"


def bogota(day: int, hour: int, minute: int = 0) -> datetime:
    """Bogota wall-clock time on January ``day``, 2030 (7 = Monday, the API's "today")."""
    return datetime(2030, 1, day, hour, minute, tzinfo=BOGOTA)


def iso_bogota(day: int, hour: int, minute: int = 0) -> str:
    """ISO 8601 with the ``-05:00`` offset, as a client in Bogota would send it."""
    return bogota(day, hour, minute).isoformat()


def create_payload(provider_id: UUID, /, **overrides: Any) -> dict[str, Any]:
    """Valid ``POST /appointments`` body: Monday 2030-01-07 10:00-10:30 in Bogota."""
    payload: dict[str, Any] = {
        "provider_id": str(provider_id),
        "patient_name": "Ana Pérez",
        "patient_email": "ana.perez@example.com",
        "starts_at": iso_bogota(7, 10),
        "ends_at": iso_bogota(7, 10, 30),
        "reason": "Control anual",
    }
    payload.update(overrides)
    return payload


def error_of(body: dict[str, Any]) -> tuple[str, list[dict[str, str]]]:
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["message"]
    return body["error"]["code"], body["error"]["details"]


def detail_fields(body: dict[str, Any]) -> set[str]:
    code, details = error_of(body)
    assert code == "validation_error"
    return {detail["field"] for detail in details}


async def count_appointments(engine: AsyncEngine) -> int:
    async with engine.connect() as connection:
        result = await connection.execute(text("SELECT count(*) FROM appointments"))
        return int(result.scalar_one())


@pytest.fixture
async def provider_id(engine: AsyncEngine) -> UUID:
    """An active provider in America/Bogota, Monday-Friday 08:00-17:00."""
    return await insert_provider(engine)
