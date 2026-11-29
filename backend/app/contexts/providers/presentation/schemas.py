"""Pydantic v2 request and response schemas of ``/providers`` (docs/04, "Profesionales").

- Working hours are ``HH:MM`` strings both ways (``HourMinute``): seconds, a single-digit
  hour and ``24:00`` are rejected, and ``time`` values are serialized as ``"08:00"``
  instead of Pydantic's default ``"08:00:00"``.
- ``full_name`` and ``specialty`` are normalized like the domain (trim, collapsed spaces)
  *before* their length is checked, so the API and the domain agree on what is valid.
- Every rule the domain also checks (lengths, IANA zone, weekday, ``start_time <
  end_time``, slot length) is validated here first, so the client gets ``validation_error``
  with per-field ``details``. Overlapping blocks are a domain rule only
  (``overlapping_working_blocks``).
- Response datetimes are converted to UTC, which Pydantic renders with ``Z``.
"""

import datetime as dt
import re
from typing import Annotated, Any, Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    PlainValidator,
    StrictBool,
    StringConstraints,
    ValidationInfo,
    WithJsonSchema,
    field_validator,
)

from app.contexts.providers.domain.entities import (
    DEFAULT_TIMEZONE,
    FULL_NAME_MAX_LENGTH,
    FULL_NAME_MIN_LENGTH,
    TIMEZONE_MAX_LENGTH,
)
from app.contexts.providers.domain.value_objects import (
    SPECIALTY_MAX_LENGTH,
    SPECIALTY_MIN_LENGTH,
    normalize_spaces,
)

HH_MM_PATTERN = r"^([01]\d|2[0-3]):[0-5]\d$"
_HH_MM = re.compile(HH_MM_PATTERN)
TIME_FORMAT_MESSAGE = "La hora debe tener el formato HH:MM (por ejemplo, 08:30)."
START_BEFORE_END_MESSAGE = "La hora de inicio del bloque debe ser anterior a la hora de fin."

PROVIDER_ID_EXAMPLE = "8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10"
MORNING_BLOCK_EXAMPLE: dict[str, Any] = {
    "weekday": 0,
    "start_time": "08:00",
    "end_time": "12:00",
    "slot_minutes": 30,
}
AFTERNOON_BLOCK_EXAMPLE: dict[str, Any] = {
    **MORNING_BLOCK_EXAMPLE,
    "start_time": "14:00",
    "end_time": "18:00",
}
PROVIDER_EXAMPLE: dict[str, Any] = {
    "id": PROVIDER_ID_EXAMPLE,
    "full_name": "Laura Gómez",
    "specialty": "Medicina general",
    "timezone": "America/Bogota",
    "is_active": True,
    "working_blocks": [MORNING_BLOCK_EXAMPLE],
    "created_at": "2026-11-28T15:00:00Z",
}
FIRST_SLOT_EXAMPLE: dict[str, Any] = {
    "starts_at": "2026-12-02T13:00:00Z",
    "ends_at": "2026-12-02T13:30:00Z",
}
SECOND_SLOT_EXAMPLE: dict[str, Any] = {
    "starts_at": "2026-12-02T13:30:00Z",
    "ends_at": "2026-12-02T14:00:00Z",
}


# --- Reusable field types ------------------------------------------------------------------


def _parse_hour_minute(value: object) -> dt.time:
    """``"HH:MM"`` -> ``time``. Naive whole-minute ``time`` values pass through (responses)."""
    if isinstance(value, dt.time):
        if value.tzinfo is None and not value.second and not value.microsecond:
            return value
    elif isinstance(value, str) and _HH_MM.fullmatch(value):
        hours, minutes = value.split(":")
        return dt.time(int(hours), int(minutes))
    raise ValueError(TIME_FORMAT_MESSAGE)


def _format_hour_minute(value: dt.time) -> str:
    return value.strftime("%H:%M")


HourMinute = Annotated[
    dt.time,
    PlainValidator(_parse_hour_minute),
    PlainSerializer(_format_hour_minute, return_type=str),
    WithJsonSchema({"type": "string", "pattern": HH_MM_PATTERN, "examples": ["08:00"]}),
]
"""Wall-clock time in the provider's zone, ``HH:MM`` (``00:00`` to ``23:59``)."""


def _normalize_text(value: object) -> object:
    return normalize_spaces(value) if isinstance(value, str) else value


FullName = Annotated[
    str,
    StringConstraints(min_length=FULL_NAME_MIN_LENGTH, max_length=FULL_NAME_MAX_LENGTH),
    BeforeValidator(_normalize_text),
]
SpecialtyName = Annotated[
    str,
    StringConstraints(min_length=SPECIALTY_MIN_LENGTH, max_length=SPECIALTY_MAX_LENGTH),
    BeforeValidator(_normalize_text),
]
SlotMinutes = Literal[15, 20, 30, 45, 60]


def _to_utc(value: dt.datetime) -> dt.datetime:
    return value.astimezone(dt.UTC)


UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]
"""Timezone-aware datetime normalized to UTC (rendered as ``...Z``)."""


# --- Requests and responses ----------------------------------------------------------------


class WorkingBlockSchema(BaseModel):
    """Weekly working window, in the provider's local time."""

    model_config = ConfigDict(json_schema_extra={"examples": [MORNING_BLOCK_EXAMPLE]})

    weekday: int = Field(ge=0, le=6, description="Día de la semana: 0 = lunes ... 6 = domingo.")
    start_time: HourMinute = Field(description="Hora local de inicio (`HH:MM`).")
    end_time: HourMinute = Field(
        description="Hora local de fin (`HH:MM`), posterior al inicio; como máximo `23:59`."
    )
    slot_minutes: SlotMinutes = Field(description="Duración de cada hueco en minutos.")

    @field_validator("end_time")
    @classmethod
    def _end_after_start(cls, end_time: dt.time, info: ValidationInfo) -> dt.time:
        # Reported on ``end_time`` (``working_blocks.0.end_time``); skipped when
        # ``start_time`` itself was invalid, which is already reported.
        start_time = info.data.get("start_time")
        if start_time is not None and end_time <= start_time:
            raise ValueError(START_BEFORE_END_MESSAGE)
        return end_time


class RegisterProviderRequest(BaseModel):
    """Body of ``POST /providers``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "full_name": "Laura Gómez",
                    "specialty": "Medicina general",
                    "timezone": "America/Bogota",
                    "working_blocks": [MORNING_BLOCK_EXAMPLE, AFTERNOON_BLOCK_EXAMPLE],
                }
            ]
        }
    )

    full_name: FullName = Field(
        description="Nombre completo (2-120 caracteres tras recortar y colapsar espacios)."
    )
    specialty: SpecialtyName = Field(
        description="Especialidad (2-80 caracteres tras recortar y colapsar espacios)."
    )
    timezone: str = Field(
        default=DEFAULT_TIMEZONE,
        description="Zona horaria IANA en la que se interpretan los bloques.",
    )
    working_blocks: list[WorkingBlockSchema] = Field(
        default_factory=list,
        description="Horario semanal; puede estar vacío. Sin bloques solapados el mismo día.",
    )

    @field_validator("timezone")
    @classmethod
    def _valid_iana_zone(cls, value: str) -> str:
        key = value.strip()
        message = f"La zona horaria '{value}' no es una zona IANA válida."
        if not key or len(key) > TIMEZONE_MAX_LENGTH:
            raise ValueError(message)
        try:
            ZoneInfo(key)
        except (ZoneInfoNotFoundError, ValueError, OSError) as error:
            # OSError: with the tzdata package a region such as "America" is a directory.
            raise ValueError(message) from error
        return key


class ReplaceScheduleRequest(BaseModel):
    """Body of ``PUT /providers/{provider_id}/schedule``: the whole new schedule."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"working_blocks": [MORNING_BLOCK_EXAMPLE, AFTERNOON_BLOCK_EXAMPLE]}]
        }
    )

    working_blocks: list[WorkingBlockSchema] = Field(
        description="Horario semanal completo; una lista vacía deja al profesional sin horario."
    )


class ChangeProviderStatusRequest(BaseModel):
    """Body of ``PATCH /providers/{provider_id}/status``."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"is_active": False}]})

    is_active: StrictBool = Field(description="`false` desactiva y `true` reactiva.")


class ProviderResponse(BaseModel):
    """A provider, as returned by every ``/providers`` endpoint."""

    model_config = ConfigDict(json_schema_extra={"examples": [PROVIDER_EXAMPLE]})

    id: UUID
    full_name: str
    specialty: str
    timezone: str
    is_active: bool
    working_blocks: list[WorkingBlockSchema] = Field(
        description="Ordenados por `weekday` y luego `start_time`."
    )
    created_at: UtcDatetime


class ProviderPageResponse(BaseModel):
    """One page of ``GET /providers``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"items": [PROVIDER_EXAMPLE], "total": 1, "limit": 20, "offset": 0}]
        }
    )

    items: list[ProviderResponse]
    total: int = Field(description="Total de coincidencias, sin importar `limit` y `offset`.")
    limit: int
    offset: int


class TimeSlotResponse(BaseModel):
    """A free slot ``[starts_at, ends_at)`` in UTC."""

    model_config = ConfigDict(json_schema_extra={"examples": [FIRST_SLOT_EXAMPLE]})

    starts_at: UtcDatetime
    ends_at: UtcDatetime


class ProviderAvailabilityResponse(BaseModel):
    """Free slots of a provider on one local date."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "provider_id": PROVIDER_ID_EXAMPLE,
                    "date": "2026-12-02",
                    "timezone": "America/Bogota",
                    "slots": [FIRST_SLOT_EXAMPLE, SECOND_SLOT_EXAMPLE],
                }
            ]
        }
    )

    provider_id: UUID
    date: dt.date = Field(description="Fecha local del profesional (`YYYY-MM-DD`).")
    timezone: str
    slots: list[TimeSlotResponse] = Field(description="Huecos libres en UTC, ordenados.")
