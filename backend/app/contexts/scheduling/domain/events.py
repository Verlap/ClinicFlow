"""Domain events recorded by ``Appointment`` for a future ``notifications`` context.

Nothing dispatches them yet: the aggregate collects them and ``pull_events()`` hands them
over once. Adding a dispatcher later does not require changing the aggregate.
"""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.contexts.scheduling.domain.value_objects import AppointmentStatus, TimeSlot


@dataclass(frozen=True, slots=True, kw_only=True)
class AppointmentEvent:
    appointment_id: UUID
    occurred_at: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class AppointmentScheduled(AppointmentEvent):
    provider_id: UUID
    time_slot: TimeSlot


@dataclass(frozen=True, slots=True, kw_only=True)
class AppointmentRescheduled(AppointmentEvent):
    previous_slot: TimeSlot
    new_slot: TimeSlot


@dataclass(frozen=True, slots=True, kw_only=True)
class AppointmentStatusChanged(AppointmentEvent):
    previous_status: AppointmentStatus
    new_status: AppointmentStatus
