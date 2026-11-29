"""Shared constants and builders for the ``scheduling`` unit tests."""

from datetime import UTC, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from app.contexts.scheduling.application.ports import ProviderSnapshot, WorkingWindow
from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.value_objects import (
    AppointmentStatus,
    PatientContact,
    TimeSlot,
)

BOGOTA = ZoneInfo("America/Bogota")  # UTC-5 all year (no DST)

# Sunday 2030-01-06 07:00 in Bogota. Every "Monday" below (2030-01-07) is in the future.
NOW = datetime(2030, 1, 6, 12, 0, tzinfo=UTC)

PROVIDER_ID = UUID("8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10")
OTHER_PROVIDER_ID = UUID("1d2b3c4d-0000-4000-8000-000000000002")

MONDAY = 0
TUESDAY = 1


def bogota(day: int, hour: int, minute: int = 0) -> datetime:
    """Local Bogota wall-clock time on January ``day``, 2030 (7 = Monday)."""
    return datetime(2030, 1, day, hour, minute, tzinfo=BOGOTA)


def utc(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2030, 1, day, hour, minute, tzinfo=UTC)


def local_slot(day: int, start: tuple[int, int], end: tuple[int, int]) -> TimeSlot:
    """Slot from local Bogota (hour, minute) pairs on the same January ``day``."""
    return TimeSlot(starts_at=bogota(day, *start), ends_at=bogota(day, *end))


def window(weekday: int, start: str, end: str) -> WorkingWindow:
    return WorkingWindow(
        weekday=weekday, start_time=time.fromisoformat(start), end_time=time.fromisoformat(end)
    )


def provider_snapshot(
    *,
    provider_id: UUID = PROVIDER_ID,
    is_active: bool = True,
    timezone: str = "America/Bogota",
    windows: tuple[WorkingWindow, ...] | None = None,
) -> ProviderSnapshot:
    """Monday 08:00-12:00 and 14:00-18:00, Tuesday 08:00-12:00 (local time) by default."""
    if windows is None:
        windows = (
            window(MONDAY, "08:00", "12:00"),
            window(MONDAY, "14:00", "18:00"),
            window(TUESDAY, "08:00", "12:00"),
        )
    return ProviderSnapshot(
        id=provider_id, is_active=is_active, timezone=timezone, working_windows=windows
    )


def make_appointment(
    *,
    provider_id: UUID = PROVIDER_ID,
    starts_at: datetime | None = None,
    minutes: int = 30,
    status: AppointmentStatus = AppointmentStatus.SCHEDULED,
    patient_name: str = "Ana Pérez",
    patient_email: str = "ana.perez@example.com",
    reason: str | None = None,
    created_at: datetime = NOW,
) -> Appointment:
    """Build an appointment directly (reconstitution path, as a repository would)."""
    start = starts_at if starts_at is not None else bogota(7, 10)
    return Appointment(
        provider_id=provider_id,
        patient=PatientContact(name=patient_name, email=patient_email),
        time_slot=TimeSlot(starts_at=start, ends_at=start + timedelta(minutes=minutes)),
        status=status,
        reason=reason,
        created_at=created_at,
        updated_at=created_at,
    )
