"""Demo data (``uv run python -m app.scripts.seed``). Idempotent.

Creates five providers with a Monday-Friday schedule in ``America/Bogota`` and about a dozen
appointments over the next seven days, relative to today, so the demo always has future
data. Everything goes through the domain entities and the repositories of each context, so
the seed obeys the same invariants as the API (working blocks, time slots, transitions).

Idempotency:
- Providers have fixed ids; an existing provider is left untouched.
- Appointment ids are derived from (provider, local start), so running twice on the same day
  adds nothing. A planned appointment is also skipped when its slot is already taken by an
  active appointment, so runs on later days never collide with earlier ones.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from uuid import UUID, uuid5
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession

from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.value_objects import Specialty, WorkingBlock
from app.contexts.providers.infrastructure.repositories import SqlAlchemyProviderRepository
from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.value_objects import (
    AppointmentStatus,
    PatientContact,
    TimeSlot,
)
from app.contexts.scheduling.infrastructure.repositories import SqlAlchemyAppointmentRepository
from app.shared.domain.clock import Clock, SystemClock
from app.shared.infrastructure.db import SqlAlchemyUnitOfWork, get_engine, get_session_factory

logger = logging.getLogger("app.seed")

TIMEZONE = "America/Bogota"
SEED_NAMESPACE = UUID("6f1c3c52-8f0e-4d43-9a57-2b6f5f0c9e11")
DAYS_AHEAD = 7


@dataclass(frozen=True, slots=True)
class _ProviderSeed:
    id: UUID
    full_name: str
    specialty: str
    morning: tuple[time, time]
    afternoon: tuple[time, time] | None
    slot_minutes: int


PROVIDERS: tuple[_ProviderSeed, ...] = (
    _ProviderSeed(
        UUID("8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10"),
        "Laura Gómez",
        "Medicina general",
        (time(8), time(12)),
        (time(14), time(18)),
        30,
    ),
    _ProviderSeed(
        UUID("2d7b9a4c-6e1f-4c8a-b3d2-5f0e7a9c1b20"),
        "Andrés Rojas",
        "Pediatría",
        (time(7), time(13)),
        None,
        20,
    ),
    _ProviderSeed(
        UUID("5a3e8c1d-9b7f-4e2a-a6c4-1d8f3b5e7a30"),
        "Camila Herrera",
        "Dermatología",
        (time(9), time(12)),
        (time(14), time(17)),
        45,
    ),
    _ProviderSeed(
        UUID("7f2c4e6a-1b3d-4a5f-8c9e-0d2b4f6a8c40"),
        "Julián Martínez",
        "Cardiología",
        (time(8), time(12)),
        (time(13), time(16)),
        60,
    ),
    _ProviderSeed(
        UUID("9e4a6c8f-3d5b-4f7a-9b1c-2e4d6f8a0b50"),
        "Valentina Castro",
        "Psicología",
        (time(10), time(13)),
        (time(15), time(19)),
        60,
    ),
)


@dataclass(frozen=True, slots=True)
class _AppointmentSeed:
    provider: int  # index in PROVIDERS
    workday: int  # n-th upcoming weekday (0 = the first one after today)
    start: time  # local time, aligned with the provider's slots
    patient_name: str
    patient_email: str
    reason: str | None
    status: AppointmentStatus


_S = AppointmentStatus
APPOINTMENTS: tuple[_AppointmentSeed, ...] = (
    _AppointmentSeed(
        0, 0, time(8), "Ana Pérez", "ana.perez@example.com", "Control anual", _S.CONFIRMED
    ),
    _AppointmentSeed(
        0, 0, time(9, 30), "Carlos Ruiz", "carlos.ruiz@example.com", None, _S.SCHEDULED
    ),
    _AppointmentSeed(
        0, 2, time(15), "María López", "maria.lopez@example.com", "Dolor de cabeza", _S.SCHEDULED
    ),
    _AppointmentSeed(
        1, 0, time(7, 20), "Sofía Díaz", "sofia.diaz@example.com", "Vacunación", _S.CONFIRMED
    ),
    _AppointmentSeed(
        1, 1, time(10), "Mateo Vargas", "mateo.vargas@example.com", None, _S.CANCELLED
    ),
    _AppointmentSeed(
        1,
        3,
        time(8, 40),
        "Isabella Moreno",
        "isabella.moreno@example.com",
        "Control de crecimiento",
        _S.SCHEDULED,
    ),
    _AppointmentSeed(
        2,
        1,
        time(9),
        "Daniel Torres",
        "daniel.torres@example.com",
        "Revisión de lunares",
        _S.SCHEDULED,
    ),
    _AppointmentSeed(
        2, 2, time(14, 45), "Valeria Ramírez", "valeria.ramirez@example.com", None, _S.CONFIRMED
    ),
    _AppointmentSeed(
        3,
        0,
        time(13),
        "Santiago Jiménez",
        "santiago.jimenez@example.com",
        "Electrocardiograma",
        _S.SCHEDULED,
    ),
    _AppointmentSeed(
        3, 3, time(9), "Luciana Gutiérrez", "luciana.gutierrez@example.com", "Chequeo", _S.CANCELLED
    ),
    _AppointmentSeed(
        4,
        1,
        time(11),
        "Tomás Sánchez",
        "tomas.sanchez@example.com",
        "Primera consulta",
        _S.CONFIRMED,
    ),
    _AppointmentSeed(
        4, 4, time(16), "Emilia Navarro", "emilia.navarro@example.com", None, _S.SCHEDULED
    ),
)

# Paths through the state machine from SCHEDULED to each seeded status.
_TRANSITIONS: dict[AppointmentStatus, tuple[AppointmentStatus, ...]] = {
    _S.SCHEDULED: (),
    _S.CONFIRMED: (_S.CONFIRMED,),
    _S.CANCELLED: (_S.CANCELLED,),
}


@dataclass(slots=True)
class SeedReport:
    providers_created: int = 0
    appointments_created: int = 0
    appointments_skipped: int = 0


def _provider(seed: _ProviderSeed, now: datetime) -> Provider:
    windows = [seed.morning] + ([seed.afternoon] if seed.afternoon else [])
    blocks = [
        WorkingBlock(weekday=day, start_time=start, end_time=end, slot_minutes=seed.slot_minutes)
        for day in range(5)
        for start, end in windows
    ]
    return Provider(
        id=seed.id,
        full_name=seed.full_name,
        specialty=Specialty(seed.specialty),
        timezone=TIMEZONE,
        created_at=now,
        working_blocks=tuple(blocks),
    )


def upcoming_workdays(today: date, count: int = DAYS_AHEAD) -> list[date]:
    """Weekdays (Monday-Friday) among the ``count`` days after ``today``."""
    days = (today + timedelta(days=offset) for offset in range(1, count + 1))
    return [day for day in days if day.weekday() < 5]


def _appointment(
    seed: _AppointmentSeed, provider: _ProviderSeed, day: date, now: datetime
) -> Appointment:
    zone = ZoneInfo(TIMEZONE)
    starts_at = datetime.combine(day, seed.start, tzinfo=zone)
    slot = TimeSlot(
        starts_at=starts_at, ends_at=starts_at + timedelta(minutes=provider.slot_minutes)
    )
    appointment = Appointment.schedule(
        provider_id=provider.id,
        patient=PatientContact(name=seed.patient_name, email=seed.patient_email),
        time_slot=slot,
        reason=seed.reason,
        now=now,
    )
    appointment.id = uuid5(SEED_NAMESPACE, f"{provider.id}:{starts_at.isoformat()}")
    for next_status in _TRANSITIONS[seed.status]:
        appointment.change_status(next_status, now=now)
    appointment.pull_events()  # seeding is not a business event
    return appointment


async def seed(session: AsyncSession, clock: Clock) -> SeedReport:
    """Insert the demo data that is missing and commit once."""
    now = clock.now()
    report = SeedReport()
    providers = SqlAlchemyProviderRepository(session)
    appointments = SqlAlchemyAppointmentRepository(session)

    for provider_seed in PROVIDERS:
        if await providers.get(provider_seed.id) is None:
            await providers.add(_provider(provider_seed, now))
            report.providers_created += 1

    workdays = upcoming_workdays(now.astimezone(ZoneInfo(TIMEZONE)).date())
    # Any seven consecutive days contain exactly five weekdays, so every ``workday`` exists.
    for appointment_seed in APPOINTMENTS:
        provider_seed = PROVIDERS[appointment_seed.provider]
        appointment = _appointment(
            appointment_seed, provider_seed, workdays[appointment_seed.workday], now
        )
        taken = await appointments.find_overlapping_active(
            provider_id=appointment.provider_id,
            starts_at=appointment.time_slot.starts_at,
            ends_at=appointment.time_slot.ends_at,
        )
        if await appointments.get(appointment.id) is not None or taken:
            report.appointments_skipped += 1
            continue
        await appointments.add(appointment)
        report.appointments_created += 1

    await SqlAlchemyUnitOfWork(session).commit()
    return report


async def main() -> None:
    try:
        async with get_session_factory()() as session:
            report = await seed(session, SystemClock())
    finally:
        await get_engine().dispose()
    logger.info(
        "Seed: %d profesionales y %d citas creadas; %d citas omitidas (ya existían).",
        report.providers_created,
        report.appointments_created,
        report.appointments_skipped,
    )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    asyncio.run(main())
