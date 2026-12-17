"""Request and response schemas of ``/appointments`` (docs/04-api-contract.md, "Citas").

Input date-times are ``AwareDatetime``: a value without time zone is a ``validation_error``.
Responses always carry UTC date-times, rendered with ``Z``. The cross-field checks
(``ends_at`` after ``starts_at``, ``date_to`` not before ``date_from``) are field validators on
the later field, so the error ``details`` point at that field, as in the contract's example.
"""

from datetime import UTC, datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    JsonValue,
    ValidationInfo,
    field_validator,
)

from app.contexts.scheduling.application.queries import DEFAULT_PAGE_LIMIT, MAX_PAGE_LIMIT
from app.contexts.scheduling.domain.entities import MAX_REASON_LENGTH, Appointment
from app.contexts.scheduling.domain.repositories import AppointmentSortField
from app.contexts.scheduling.domain.value_objects import (
    PATIENT_EMAIL_MAX_LENGTH,
    PATIENT_NAME_MAX_LENGTH,
    PATIENT_NAME_MIN_LENGTH,
    AppointmentStatus,
)
from app.shared.domain.sorting import SortDirection

ENDS_AFTER_STARTS_MESSAGE = "ends_at debe ser posterior a starts_at"
DATE_TO_MESSAGE = "date_to no puede ser anterior a date_from"

_EXAMPLE_ID = "0b6a3c1d-5a7e-4a84-a3a9-1f2c8f1f7e55"
_EXAMPLE_PROVIDER_ID = "8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10"
_EXAMPLE_APPOINTMENT: dict[str, JsonValue] = {
    "id": _EXAMPLE_ID,
    "provider_id": _EXAMPLE_PROVIDER_ID,
    "patient_name": "Ana Pérez",
    "patient_email": "ana.perez@example.com",
    "starts_at": "2026-12-02T15:00:00Z",
    "ends_at": "2026-12-02T15:30:00Z",
    "status": "scheduled",
    "reason": "Control anual",
    "allowed_transitions": ["confirmed", "cancelled", "no_show"],
    "created_at": "2026-11-28T15:00:00Z",
    "updated_at": "2026-11-28T15:00:00Z",
}


def _to_utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC)


UtcDatetime = Annotated[AwareDatetime, AfterValidator(_to_utc)]

# Targets of PATCH /status: "scheduled" is only an initial state, never a target.
StatusTarget = Literal["confirmed", "completed", "cancelled", "no_show"]


class _SlotInput(BaseModel):
    starts_at: AwareDatetime = Field(
        description="Inicio de la cita, ISO 8601 con zona horaria (`Z` o `-05:00`)."
    )
    ends_at: AwareDatetime = Field(
        description="Fin de la cita (exclusivo), posterior a `starts_at`; máximo 4 horas."
    )

    @field_validator("ends_at")
    @classmethod
    def _ends_after_starts(cls, ends_at: datetime, info: ValidationInfo) -> datetime:
        starts_at = info.data.get("starts_at")
        if isinstance(starts_at, datetime) and ends_at <= starts_at:
            raise ValueError(ENDS_AFTER_STARTS_MESSAGE)
        return ends_at


class AppointmentCreate(_SlotInput):
    """Body of ``POST /appointments``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "provider_id": _EXAMPLE_PROVIDER_ID,
                    "patient_name": "Ana Pérez",
                    "patient_email": "ana.perez@example.com",
                    "starts_at": "2026-12-02T10:00:00-05:00",
                    "ends_at": "2026-12-02T10:30:00-05:00",
                    "reason": "Control anual",
                }
            ]
        }
    )

    provider_id: UUID = Field(description="Profesional con quien se agenda la cita.")
    patient_name: str = Field(
        min_length=PATIENT_NAME_MIN_LENGTH,
        max_length=PATIENT_NAME_MAX_LENGTH,
        description="Nombre del paciente (2 a 120 caracteres).",
    )
    patient_email: Annotated[EmailStr, Field(max_length=PATIENT_EMAIL_MAX_LENGTH)] = Field(
        description="Correo del paciente; se guarda en minúsculas."
    )
    reason: str | None = Field(
        default=None,
        max_length=MAX_REASON_LENGTH,
        description="Motivo de la consulta (opcional, máximo 500 caracteres).",
    )


class AppointmentReschedule(_SlotInput):
    """Body of ``PATCH /appointments/{appointment_id}/reschedule``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"starts_at": "2026-12-04T15:30:00-05:00", "ends_at": "2026-12-04T16:00:00-05:00"}
            ]
        }
    )


class AppointmentStatusUpdate(BaseModel):
    """Body of ``PATCH /appointments/{appointment_id}/status``."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"status": "confirmed"}]})

    status: StatusTarget = Field(
        description="Nuevo estado. Debe ser una de las `allowed_transitions` de la cita."
    )

    def target_status(self) -> AppointmentStatus:
        return AppointmentStatus(self.status)


class AppointmentListParams(BaseModel):
    """Query parameters of ``GET /appointments``."""

    provider_id: UUID | None = Field(default=None, description="Solo citas de este profesional.")
    status: AppointmentStatus | None = Field(default=None, description="Solo citas en este estado.")
    date_from: AwareDatetime | None = Field(
        default=None,
        description="Inicio (incluido) del rango sobre `starts_at`, con zona horaria.",
    )
    date_to: AwareDatetime | None = Field(
        default=None,
        description="Fin (excluido) del rango sobre `starts_at`, con zona horaria.",
    )
    sort_by: AppointmentSortField = Field(
        default=AppointmentSortField.STARTS_AT,
        description="Columna de orden. `status` sigue el ciclo de vida de la cita.",
    )
    sort_dir: SortDirection = Field(
        default=SortDirection.ASC, description="Sentido del orden: `asc` o `desc`."
    )
    limit: int = Field(
        default=DEFAULT_PAGE_LIMIT,
        ge=1,
        le=MAX_PAGE_LIMIT,
        description="Tamaño de la página (1 a 100).",
    )
    offset: int = Field(default=0, ge=0, description="Citas a omitir antes de la página.")

    @field_validator("date_to")
    @classmethod
    def _date_to_not_before_date_from(
        cls, date_to: datetime | None, info: ValidationInfo
    ) -> datetime | None:
        date_from = info.data.get("date_from")
        if date_to is not None and isinstance(date_from, datetime) and date_to < date_from:
            raise ValueError(DATE_TO_MESSAGE)
        return date_to


class AppointmentResponse(BaseModel):
    """The ``Appointment`` object of the contract."""

    model_config = ConfigDict(json_schema_extra={"examples": [_EXAMPLE_APPOINTMENT]})

    id: UUID
    provider_id: UUID
    patient_name: str
    patient_email: str
    starts_at: UtcDatetime
    ends_at: UtcDatetime
    status: AppointmentStatus
    reason: str | None
    allowed_transitions: list[AppointmentStatus] = Field(
        description="Estados a los que puede pasar la cita (calculado por el backend)."
    )
    created_at: UtcDatetime
    updated_at: UtcDatetime

    @classmethod
    def from_entity(cls, appointment: Appointment) -> Self:
        return cls(
            id=appointment.id,
            provider_id=appointment.provider_id,
            patient_name=appointment.patient.name,
            patient_email=appointment.patient.email,
            starts_at=appointment.time_slot.starts_at,
            ends_at=appointment.time_slot.ends_at,
            status=appointment.status,
            reason=appointment.reason,
            allowed_transitions=list(appointment.allowed_transitions),
            created_at=appointment.created_at,
            updated_at=appointment.updated_at,
        )


class AppointmentListResponse(BaseModel):
    """One page of ``GET /appointments``; ``total`` ignores ``limit``/``offset``."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"items": [_EXAMPLE_APPOINTMENT], "total": 42, "limit": 20, "offset": 0}]
        }
    )

    items: list[AppointmentResponse]
    total: int
    limit: int
    offset: int


def to_response(appointment: Appointment) -> AppointmentResponse:
    return AppointmentResponse.from_entity(appointment)
