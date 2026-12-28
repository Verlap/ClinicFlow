"""Acceptance criterion of phase 3: two simultaneous bookings of one slot -> one 201, one 409.

Each request runs in its own session and transaction (``api_client``). Whichever request
reaches the database second fails either in the use case's pre-check (if the first one has
already committed) or on the ``appointments_no_overlap`` exclusion constraint (if both
pre-checks ran before either commit). The second test forces the latter interleaving, so the
database guarantee is exercised deterministically rather than by luck.

The second half covers concurrent changes to one existing appointment (cancel, reschedule,
complete): the row is locked when it is loaded for writing, so the second request validates
the state the first one left instead of overwriting it.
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
UPDATE_RACE_ROUNDS = 30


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


# --- Concurrent changes to one existing appointment -----------------------------------------


async def _book(api_client: AsyncClient, provider_id: UUID) -> str:
    response = await api_client.post(APPOINTMENTS_URL, json=create_payload(provider_id))
    assert response.status_code == 201
    return str(response.json()["id"])


async def _change_status(api_client: AsyncClient, appointment_id: str, status: str) -> Response:
    return await api_client.patch(
        f"{APPOINTMENTS_URL}/{appointment_id}/status", json={"status": status}
    )


async def _reschedule(api_client: AsyncClient, appointment_id: str) -> Response:
    return await api_client.patch(
        f"{APPOINTMENTS_URL}/{appointment_id}/reschedule",
        json={"starts_at": iso_bogota(7, 11), "ends_at": iso_bogota(7, 11, 30)},
    )


async def _stored_status(engine: AsyncEngine, appointment_id: str) -> str:
    async with engine.connect() as connection:
        result = await connection.execute(
            text("SELECT status FROM appointments WHERE id = :id"), {"id": UUID(appointment_id)}
        )
        return str(result.scalar_one())


async def _wait_until_a_request_is_blocked(engine: AsyncEngine) -> None:
    """Return once another connection to the test database is waiting for a lock."""
    waiting = text(
        "SELECT count(*) FROM pg_stat_activity "
        "WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    async with asyncio.timeout(BARRIER_TIMEOUT_SECONDS):
        while True:
            async with engine.connect() as connection:
                if (await connection.execute(waiting)).scalar_one() > 0:
                    return
            await asyncio.sleep(0.02)


async def test_a_cancelled_appointment_is_never_revived_by_a_concurrent_reschedule(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    for _ in range(UPDATE_RACE_ROUNDS):
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE appointments"))
        appointment_id = await _book(api_client, provider_id)

        cancelled, rescheduled = await asyncio.gather(
            _change_status(api_client, appointment_id, "cancelled"),
            _reschedule(api_client, appointment_id),
        )

        # Cancelling is valid before and after rescheduling; rescheduling only before.
        assert cancelled.status_code == 200
        if rescheduled.status_code != 200:
            assert rescheduled.status_code == 422
            assert error_of(rescheduled.json()) == ("invalid_status_transition", [])
        assert await _stored_status(engine, appointment_id) == "cancelled"


async def test_concurrent_cancel_and_complete_accept_exactly_one(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    for _ in range(UPDATE_RACE_ROUNDS):
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE appointments"))
        appointment_id = await _book(api_client, provider_id)
        confirmed = await _change_status(api_client, appointment_id, "confirmed")
        assert confirmed.status_code == 200

        responses = await asyncio.gather(
            _change_status(api_client, appointment_id, "cancelled"),
            _change_status(api_client, appointment_id, "completed"),
        )

        assert Counter(response.status_code for response in responses) == {200: 1, 422: 1}
        winner = next(response for response in responses if response.status_code == 200)
        loser = next(response for response in responses if response.status_code == 422)
        assert error_of(loser.json()) == ("invalid_status_transition", [])
        assert await _stored_status(engine, appointment_id) == winner.json()["status"]


async def test_reschedule_waits_for_an_uncommitted_cancellation_and_then_rejects(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    """Forces the interleaving: the cancellation is written but not committed yet."""
    appointment_id = await _book(api_client, provider_id)

    async with engine.connect() as cancelling:
        await cancelling.execute(
            text("UPDATE appointments SET status = 'cancelled' WHERE id = :id"),
            {"id": UUID(appointment_id)},
        )
        request = asyncio.create_task(_reschedule(api_client, appointment_id))
        await _wait_until_a_request_is_blocked(engine)
        await cancelling.commit()

    response = await request
    assert response.status_code == 422
    assert error_of(response.json()) == ("invalid_status_transition", [])
    assert await _stored_status(engine, appointment_id) == "cancelled"
