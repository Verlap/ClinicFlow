"""Shared infrastructure against the real database: health probe and migrated schema."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine

from app import __version__
from tests.integration.helpers import insert_appointment, insert_provider

START = datetime(2030, 1, 7, 15, 0, tzinfo=UTC)
HALF_HOUR = timedelta(minutes=30)


async def test_health_with_db_reports_database_ok(api_client: AsyncClient) -> None:
    response = await api_client.get("/api/v1/health", params={"db": "true"})

    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "version": __version__,
        "environment": "test",
        "database": "ok",
    }


async def test_migration_creates_tables_with_row_level_security(engine: AsyncEngine) -> None:
    async with engine.connect() as connection:
        rows = await connection.execute(
            text(
                "SELECT relname, relrowsecurity FROM pg_class WHERE relname IN"
                " ('providers', 'provider_working_blocks', 'appointments')"
            )
        )
        security: dict[str, bool] = dict(rows.all())

    assert security == {"providers": True, "provider_working_blocks": True, "appointments": True}


async def test_exclusion_constraint_allows_contiguous_and_inactive_but_rejects_overlap(
    engine: AsyncEngine,
) -> None:
    provider_id = await insert_provider(engine)
    await insert_appointment(
        engine, provider_id=provider_id, starts_at=START, ends_at=START + HALF_HOUR
    )
    # Contiguous [15:30, 16:00) and a cancelled one on the same slot are both accepted.
    await insert_appointment(
        engine, provider_id=provider_id, starts_at=START + HALF_HOUR, ends_at=START + 2 * HALF_HOUR
    )
    await insert_appointment(
        engine,
        provider_id=provider_id,
        starts_at=START,
        ends_at=START + HALF_HOUR,
        status="cancelled",
    )

    with pytest.raises(IntegrityError, match="appointments_no_overlap"):
        await insert_appointment(
            engine,
            provider_id=provider_id,
            starts_at=START + timedelta(minutes=15),
            ends_at=START + timedelta(minutes=45),
            status="confirmed",
        )


async def test_check_constraints_reject_invalid_rows(engine: AsyncEngine) -> None:
    provider_id = await insert_provider(engine)

    with pytest.raises(IntegrityError, match="ck_appointments_status_valid"):
        await insert_appointment(
            engine,
            provider_id=provider_id,
            starts_at=START,
            ends_at=START + HALF_HOUR,
            status="pending",
        )
    with pytest.raises(IntegrityError, match="ck_appointments_ends_after_starts"):
        await insert_appointment(engine, provider_id=provider_id, starts_at=START, ends_at=START)
