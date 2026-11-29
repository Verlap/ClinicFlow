"""Immutable inputs of the write use cases (built by the presentation layer)."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.contexts.scheduling.domain.value_objects import AppointmentStatus


@dataclass(frozen=True, slots=True, kw_only=True)
class ScheduleAppointmentCommand:
    provider_id: UUID
    patient_name: str
    patient_email: str
    starts_at: datetime
    ends_at: datetime
    reason: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RescheduleAppointmentCommand:
    appointment_id: UUID
    starts_at: datetime
    ends_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class ChangeAppointmentStatusCommand:
    appointment_id: UUID
    next_status: AppointmentStatus
