"""``Appointment`` aggregate root."""

from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID, uuid4

from app.contexts.scheduling.domain.events import (
    AppointmentEvent,
    AppointmentRescheduled,
    AppointmentScheduled,
    AppointmentStatusChanged,
)
from app.contexts.scheduling.domain.exceptions import (
    InvalidAppointmentReasonError,
    InvalidStatusTransitionError,
    InvalidTimeSlotError,
)
from app.contexts.scheduling.domain.value_objects import (
    AppointmentStatus,
    PatientContact,
    TimeSlot,
)

MAX_REASON_LENGTH = 500


@dataclass(slots=True, eq=False)
class Appointment:
    """An appointment of a patient with a provider (referenced only by id).

    The constructor is the reconstitution path used by repositories; new appointments are
    created with :meth:`schedule`, which enforces the creation rules. Equality is by identity.
    """

    provider_id: UUID
    patient: PatientContact
    time_slot: TimeSlot
    created_at: datetime
    updated_at: datetime
    status: AppointmentStatus = AppointmentStatus.SCHEDULED
    reason: str | None = None
    id: UUID = field(default_factory=uuid4)
    _events: list[AppointmentEvent] = field(
        default_factory=list, init=False, repr=False, compare=False
    )

    @classmethod
    def schedule(
        cls,
        *,
        provider_id: UUID,
        patient: PatientContact,
        time_slot: TimeSlot,
        now: datetime,
        reason: str | None = None,
    ) -> "Appointment":
        if time_slot.starts_before(now):
            raise InvalidTimeSlotError("No se puede agendar una cita en el pasado.")
        appointment = cls(
            provider_id=provider_id,
            patient=patient,
            time_slot=time_slot,
            reason=_clean_reason(reason),
            created_at=now,
            updated_at=now,
        )
        appointment._events.append(
            AppointmentScheduled(
                appointment_id=appointment.id,
                occurred_at=now,
                provider_id=provider_id,
                time_slot=time_slot,
            )
        )
        return appointment

    @property
    def allowed_transitions(self) -> tuple[AppointmentStatus, ...]:
        return self.status.allowed_transitions

    def ensure_can_reschedule(self, new_slot: TimeSlot, *, now: datetime) -> None:
        """Check rules 3 and 9 without mutating, so callers can validate before committing."""
        if self.status.is_terminal:
            raise InvalidStatusTransitionError(
                f"No se puede reprogramar una cita en estado '{self.status.value}'."
            )
        if new_slot.starts_before(now):
            raise InvalidTimeSlotError("La nueva fecha no puede estar en el pasado.")

    def reschedule(self, new_slot: TimeSlot, *, now: datetime) -> None:
        self.ensure_can_reschedule(new_slot, now=now)
        previous_slot = self.time_slot
        self.time_slot = new_slot
        self.updated_at = now
        self._events.append(
            AppointmentRescheduled(
                appointment_id=self.id,
                occurred_at=now,
                previous_slot=previous_slot,
                new_slot=new_slot,
            )
        )

    def change_status(self, next_status: AppointmentStatus, *, now: datetime) -> None:
        previous_status = self.status
        self.status = previous_status.transition_to(next_status)
        self.updated_at = now
        self._events.append(
            AppointmentStatusChanged(
                appointment_id=self.id,
                occurred_at=now,
                previous_status=previous_status,
                new_status=next_status,
            )
        )

    def pull_events(self) -> tuple[AppointmentEvent, ...]:
        """Return the pending domain events and clear them."""
        events = tuple(self._events)
        self._events.clear()
        return events

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Appointment):
            return NotImplemented
        return self.id == other.id

    def __hash__(self) -> int:
        return hash(self.id)


def _clean_reason(reason: str | None) -> str | None:
    if reason is None:
        return None
    cleaned = reason.strip()
    if len(cleaned) > MAX_REASON_LENGTH:
        raise InvalidAppointmentReasonError(
            f"El motivo de la cita no puede superar {MAX_REASON_LENGTH} caracteres."
        )
    return cleaned or None
