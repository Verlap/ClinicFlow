"""Acceptance criterion of phase 3: two simultaneous bookings of one slot -> one 201, one 409.

Each request runs in its own session and transaction (``api_client``). Whichever request
reaches the database second fails either in the use case's pre-check (if the first one has
already committed) or on the ``appointments_no_overlap`` exclusion constraint (if both
pre-checks ran before either commit). The second test forces the latter interleaving, so the
database guarantee is exercised deterministically rather than by luck.
"""

import asyncio
from collections import Counter
from datetime import datetime
from uuid import UUID

from fastapi import FastAPI
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.infrastructure.dependencies import get_appointment_repository
from app.contexts.scheduling.infrastructure.repositories import SqlAlchemyAppointmentRepository
from app.shared.presentation.dependencies import SessionDep
from tests.integration.scheduling.conftest import (
    APPOINTMENTS_URL,
    count_appointments,
    create_payload,
    error_of,
    iso_bogota,
)

BARRIER_TIMEOUT_SECONDS = 10
RACE_ROUNDS = 40


class BarrierRepository(SqlAlchemyAppointmentRepository):
    """Real repository that waits after the overlap pre-check until every request did it."""

    def __init__(self, session: AsyncSession, barrier: asyncio.Barrier) -> None:
        super().__init__(session)
        self._barrier = barrier

    async def find_overlapping_active(
        self,
        *,
        provider_id: UUID,
        starts_at: datetime,
        ends_at: datetime,
        exclude_id: UUID | None = None,
    ) -> list[Appointment]:
        found = await super().find_overlapping_active(
            provider_id=provider_id, starts_at=starts_at, ends_at=ends_at, exclude_id=exclude_id
        )
        async with asyncio.timeout(BARRIER_TIMEOUT_SECONDS):
            await self._barrier.wait()
        return found


async def _book_twice(api_client: AsyncClient, provider_id: UUID) -> list[Response]:
    patient_a = create_payload(provider_id, patient_name="Ana Pérez")
    # Same provider, overlapping (not identical) slot, different patient.
    patient_b = create_payload(
        provider_id,
        patient_name="Bruno Díaz",
        patient_email="bruno@example.com",
        starts_at=iso_bogota(7, 10, 15),
        ends_at=iso_bogota(7, 10, 45),
    )
    return list(
        await asyncio.gather(
            api_client.post(APPOINTMENTS_URL, json=patient_a),
            api_client.post(APPOINTMENTS_URL, json=patient_b),
        )
    )


def _assert_one_created_one_conflict(responses: list[Response]) -> None:
    assert Counter(response.status_code for response in responses) == {201: 1, 409: 1}
    conflict = next(response for response in responses if response.status_code == 409)
    assert error_of(conflict.json()) == ("slot_overlap", [])


async def _stored_ids(engine: AsyncEngine) -> list[str]:
    async with engine.connect() as connection:
        rows = await connection.execute(text("SELECT id FROM appointments"))
        return [str(row.id) for row in rows]


async def test_concurrent_bookings_of_the_same_slot_create_exactly_one_appointment(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    responses = await _book_twice(api_client, provider_id)

    _assert_one_created_one_conflict(responses)
    created = next(response for response in responses if response.status_code == 201)
    assert await _stored_ids(engine) == [created.json()["id"]]


async def test_concurrent_bookings_that_both_pass_the_pre_check_hit_the_constraint(
    integration_app: FastAPI, api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    barrier = asyncio.Barrier(2)

    def _repository(session: SessionDep) -> SqlAlchemyAppointmentRepository:
        return BarrierRepository(session, barrier)

    integration_app.dependency_overrides[get_appointment_repository] = _repository

    responses = await _book_twice(api_client, provider_id)

    _assert_one_created_one_conflict(responses)
    assert await count_appointments(engine) == 1
    # The session of the failed request was rolled back cleanly: the API keeps working.
    integration_app.dependency_overrides.pop(get_appointment_repository)
    follow_up = await api_client.post(
        APPOINTMENTS_URL,
        json=create_payload(
            provider_id, starts_at=iso_bogota(7, 11), ends_at=iso_bogota(7, 11, 30)
        ),
    )
    assert follow_up.status_code == 201


async def test_repeated_races_never_deadlock(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    """Two inserts that conflict on an exclusion constraint can deadlock inside PostgreSQL.

    Each backend inserts its index entry and then waits for the other's transaction while
    checking the constraint; PostgreSQL aborts one with ``deadlock_detected``, which would
    surface as a 500. The repository serializes writes per provider so every loser gets a
    clean 409. The deadlock is most likely with warm statement caches and an empty table
    (the conditions where it was observed), so the race is repeated under them.
    """
    warm_up = await api_client.post(APPOINTMENTS_URL, json=create_payload(provider_id))
    assert warm_up.status_code == 201

    for _ in range(RACE_ROUNDS):
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE appointments"))

        responses = await _book_twice(api_client, provider_id)

        _assert_one_created_one_conflict(responses)
        assert await count_appointments(engine) == 1
