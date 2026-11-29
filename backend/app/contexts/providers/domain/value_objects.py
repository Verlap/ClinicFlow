"""Value objects of the ``providers`` context."""

from dataclasses import dataclass
from datetime import UTC, datetime, time

from app.contexts.providers.domain.exceptions import (
    InvalidProviderDataError,
    InvalidWorkingBlockError,
)

SPECIALTY_MIN_LENGTH = 2
SPECIALTY_MAX_LENGTH = 80
ALLOWED_SLOT_MINUTES = frozenset({15, 20, 30, 45, 60})
WEEKDAY_NAMES = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


def normalize_spaces(text: str) -> str:
    """Trim and collapse every run of whitespace into a single space."""
    return " ".join(text.split())


@dataclass(frozen=True, slots=True)
class Specialty:
    value: str

    def __post_init__(self) -> None:
        value = normalize_spaces(self.value)
        if not SPECIALTY_MIN_LENGTH <= len(value) <= SPECIALTY_MAX_LENGTH:
            raise InvalidProviderDataError(
                f"La especialidad debe tener entre {SPECIALTY_MIN_LENGTH} y "
                f"{SPECIALTY_MAX_LENGTH} caracteres."
            )
        object.__setattr__(self, "value", value)

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, slots=True)
class WorkingBlock:
    """Weekly working window in the provider's local time.

    ``start_time`` and ``end_time`` are naive ``time`` values, read in the provider's
    time zone. They must be whole minutes (the API uses ``HH:MM``). A block cannot end
    at midnight: the latest representable end is 23:59.
    """

    weekday: int  # 0 = lunes ... 6 = domingo, as in date.weekday()
    start_time: time
    end_time: time
    slot_minutes: int

    def __post_init__(self) -> None:
        if not 0 <= self.weekday <= len(WEEKDAY_NAMES) - 1:
            raise InvalidWorkingBlockError(
                "El día de la semana debe estar entre 0 (lunes) y 6 (domingo)."
            )
        if self.start_time.tzinfo is not None or self.end_time.tzinfo is not None:
            raise InvalidWorkingBlockError(
                "Las horas del bloque no deben incluir zona horaria: se interpretan en la "
                "zona horaria del profesional."
            )
        for value in (self.start_time, self.end_time):
            if value.second or value.microsecond:
                raise InvalidWorkingBlockError(
                    "Las horas del bloque deben expresarse en minutos exactos (HH:MM)."
                )
        if self.start_time >= self.end_time:
            raise InvalidWorkingBlockError(
                "La hora de inicio del bloque debe ser anterior a la hora de fin."
            )
        if self.slot_minutes not in ALLOWED_SLOT_MINUTES:
            allowed = ", ".join(str(minutes) for minutes in sorted(ALLOWED_SLOT_MINUTES))
            raise InvalidWorkingBlockError(f"La duración de cada turno debe ser {allowed} minutos.")

    @property
    def weekday_name(self) -> str:
        return WEEKDAY_NAMES[self.weekday]

    def overlaps(self, other: "WorkingBlock") -> bool:
        # Half-open [start, end): 08:00-12:00 and 12:00-16:00 do not overlap.
        return (
            self.weekday == other.weekday
            and self.start_time < other.end_time
            and other.start_time < self.end_time
        )

    def describe(self) -> str:
        return f"{self.start_time:%H:%M}-{self.end_time:%H:%M}"


@dataclass(frozen=True, slots=True, order=True)
class TimeRange:
    """Half-open instant interval ``[starts_at, ends_at)`` normalized to UTC.

    Used for generated slots and for busy intervals. It is never built from user input
    (the API validates datetimes first), so invariant violations are programming errors
    and raise ``ValueError`` instead of a ``DomainError``.
    """

    starts_at: datetime
    ends_at: datetime

    def __post_init__(self) -> None:
        if self.starts_at.tzinfo is None or self.ends_at.tzinfo is None:
            raise ValueError("Las fechas del intervalo deben incluir zona horaria.")
        start = self.starts_at.astimezone(UTC)
        end = self.ends_at.astimezone(UTC)
        if end <= start:
            raise ValueError("El fin del intervalo debe ser posterior a su inicio.")
        object.__setattr__(self, "starts_at", start)
        object.__setattr__(self, "ends_at", end)

    def overlaps(self, other: "TimeRange") -> bool:
        return self.starts_at < other.ends_at and other.starts_at < self.ends_at
