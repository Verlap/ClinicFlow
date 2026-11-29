"""Value objects of the ``scheduling`` context: time slots, statuses and patient contact."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from app.contexts.scheduling.domain.exceptions import (
    InvalidPatientDataError,
    InvalidStatusTransitionError,
    InvalidTimeSlotError,
)

MAX_APPOINTMENT_DURATION = timedelta(hours=4)
PATIENT_NAME_MIN_LENGTH = 2
PATIENT_NAME_MAX_LENGTH = 120
PATIENT_EMAIL_MAX_LENGTH = 180


class AppointmentStatus(StrEnum):
    SCHEDULED = "scheduled"
    CONFIRMED = "confirmed"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"

    @property
    def is_terminal(self) -> bool:
        return self in _TERMINAL

    @property
    def blocks_schedule(self) -> bool:
        """Whether an appointment in this status occupies the provider's agenda."""
        return self in _BLOCKING

    @property
    def allowed_transitions(self) -> tuple["AppointmentStatus", ...]:
        """Valid next statuses, in declaration order (stable for API responses)."""
        allowed = _ALLOWED[self]
        return tuple(status for status in AppointmentStatus if status in allowed)

    def can_transition_to(self, next_status: "AppointmentStatus") -> bool:
        return next_status in _ALLOWED[self]

    def transition_to(self, next_status: "AppointmentStatus") -> "AppointmentStatus":
        if not self.can_transition_to(next_status):
            raise InvalidStatusTransitionError(
                f"No se puede cambiar el estado de '{self.value}' a '{next_status.value}'."
            )
        return next_status


_TERMINAL = frozenset(
    {AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}
)
_BLOCKING = frozenset({AppointmentStatus.SCHEDULED, AppointmentStatus.CONFIRMED})
_ALLOWED: dict[AppointmentStatus, frozenset[AppointmentStatus]] = {
    AppointmentStatus.SCHEDULED: frozenset(
        {AppointmentStatus.CONFIRMED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}
    ),
    AppointmentStatus.CONFIRMED: frozenset(
        {AppointmentStatus.COMPLETED, AppointmentStatus.CANCELLED, AppointmentStatus.NO_SHOW}
    ),
    AppointmentStatus.COMPLETED: frozenset(),
    AppointmentStatus.CANCELLED: frozenset(),
    AppointmentStatus.NO_SHOW: frozenset(),
}


def is_aware(moment: datetime) -> bool:
    """True when ``moment`` carries a usable UTC offset (Python's definition of aware)."""
    return moment.tzinfo is not None and moment.utcoffset() is not None


@dataclass(frozen=True, slots=True)
class TimeSlot:
    """Half-open interval ``[starts_at, ends_at)`` stored in UTC."""

    starts_at: datetime
    ends_at: datetime

    def __post_init__(self) -> None:
        if not (is_aware(self.starts_at) and is_aware(self.ends_at)):
            raise InvalidTimeSlotError("Las fechas deben incluir zona horaria.")
        start = self.starts_at.astimezone(UTC)
        end = self.ends_at.astimezone(UTC)
        if end <= start:
            raise InvalidTimeSlotError("La hora de fin debe ser posterior a la de inicio.")
        if end - start > MAX_APPOINTMENT_DURATION:
            raise InvalidTimeSlotError("Una cita no puede durar más de 4 horas.")
        object.__setattr__(self, "starts_at", start)
        object.__setattr__(self, "ends_at", end)

    @property
    def duration(self) -> timedelta:
        return self.ends_at - self.starts_at

    def overlaps(self, other: "TimeSlot") -> bool:
        # Half-open intervals: contiguous slots (10:00-10:30 and 10:30-11:00) do not overlap.
        return self.starts_at < other.ends_at and other.starts_at < self.ends_at

    def starts_before(self, moment: datetime) -> bool:
        """Whether the slot starts strictly before ``moment`` (an aware datetime)."""
        return self.starts_at < moment


@dataclass(frozen=True, slots=True)
class PatientContact:
    """Minimal invariants only; strict email validation happens at the API boundary."""

    name: str
    email: str

    def __post_init__(self) -> None:
        name = " ".join(self.name.split())
        email = self.email.strip().lower()
        if not PATIENT_NAME_MIN_LENGTH <= len(name) <= PATIENT_NAME_MAX_LENGTH:
            raise InvalidPatientDataError(
                "El nombre del paciente debe tener entre 2 y 120 caracteres."
            )
        if not _is_basic_email(email):
            raise InvalidPatientDataError("El correo del paciente no es válido.")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "email", email)


def _is_basic_email(email: str) -> bool:
    if len(email) > PATIENT_EMAIL_MAX_LENGTH or any(char.isspace() for char in email):
        return False
    local, separator, domain = email.partition("@")
    if not (separator and local and domain) or "@" in domain:
        return False
    labels = domain.split(".")
    return len(labels) >= 2 and all(labels)
