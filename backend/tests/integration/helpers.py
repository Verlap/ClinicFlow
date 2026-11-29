"""Raw SQL helpers for integration tests.

They let one context's tests create rows of the other context's tables without importing
its infrastructure (docs/02: contexts only share IDs and ports).
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, time
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


@dataclass(frozen=True, slots=True)
class BlockRow:
    weekday: int
    start_time: time
    end_time: time
    slot_minutes: int = 30


WEEKDAYS_8_TO_17 = tuple(BlockRow(day, time(8), time(17)) for day in range(5))


async def insert_provider(
    engine: AsyncEngine,
    *,
    provider_id: UUID | None = None,
    full_name: str = "Laura Gómez",
    specialty: str = "Medicina general",
    timezone: str = "America/Bogota",
    is_active: bool = True,
    blocks: Sequence[BlockRow] = WEEKDAYS_8_TO_17,
    created_at: datetime | None = None,
) -> UUID:
    """Insert a provider and its working blocks with plain SQL; return its id."""
    new_id = provider_id or uuid4()
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO providers (id, full_name, specialty, timezone, is_active, created_at)"
                " VALUES (:id, :full_name, :specialty, :timezone, :is_active, :created_at)"
            ),
            {
                "id": new_id,
                "full_name": full_name,
                "specialty": specialty,
                "timezone": timezone,
                "is_active": is_active,
                "created_at": created_at or datetime.now(UTC),
            },
        )
        for block in blocks:
            await connection.execute(
                text(
                    "INSERT INTO provider_working_blocks"
                    " (id, provider_id, weekday, start_time, end_time, slot_minutes)"
                    " VALUES (:id, :provider_id, :weekday, :start_time, :end_time, :slot_minutes)"
                ),
                {
                    "id": uuid4(),
                    "provider_id": new_id,
                    "weekday": block.weekday,
                    "start_time": block.start_time,
                    "end_time": block.end_time,
                    "slot_minutes": block.slot_minutes,
                },
            )
    return new_id


async def insert_appointment(
    engine: AsyncEngine,
    *,
    provider_id: UUID,
    starts_at: datetime,
    ends_at: datetime,
    status: str = "scheduled",
    patient_name: str = "Ana Pérez",
    patient_email: str = "ana.perez@example.com",
    reason: str | None = None,
    appointment_id: UUID | None = None,
) -> UUID:
    """Insert an appointment row with plain SQL (bypasses every business rule)."""
    new_id = appointment_id or uuid4()
    now = datetime.now(UTC)
    async with engine.begin() as connection:
        await connection.execute(
            text(
                "INSERT INTO appointments (id, provider_id, patient_name, patient_email,"
                " starts_at, ends_at, status, reason, created_at, updated_at)"
                " VALUES (:id, :provider_id, :patient_name, :patient_email,"
                " :starts_at, :ends_at, :status, :reason, :now, :now)"
            ),
            {
                "id": new_id,
                "provider_id": provider_id,
                "patient_name": patient_name,
                "patient_email": patient_email,
                "starts_at": starts_at,
                "ends_at": ends_at,
                "status": status,
                "reason": reason,
                "now": now,
            },
        )
    return new_id
