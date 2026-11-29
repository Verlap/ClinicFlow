"""Translation between the ``Appointment`` aggregate and ``AppointmentModel`` rows.

``to_domain`` reconstitutes through the entity's constructor, never through
``Appointment.schedule()``: loading must not re-apply creation rules (past appointments are
valid history) nor record domain events. Value objects still check their own invariants.
"""

from datetime import UTC, datetime

from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.value_objects import (
    AppointmentStatus,
    PatientContact,
    TimeSlot,
)
from app.contexts.scheduling.infrastructure.models import AppointmentModel


def _utc(moment: datetime) -> datetime:
    # The driver returns TIMESTAMPTZ values in the session's time zone, which may not be UTC.
    return moment.astimezone(UTC)


def to_domain(model: AppointmentModel) -> Appointment:
    return Appointment(
        id=model.id,
        provider_id=model.provider_id,
        patient=PatientContact(name=model.patient_name, email=model.patient_email),
        time_slot=TimeSlot(starts_at=model.starts_at, ends_at=model.ends_at),
        status=AppointmentStatus(model.status),
        reason=model.reason,
        created_at=_utc(model.created_at),
        updated_at=_utc(model.updated_at),
    )


def to_orm(appointment: Appointment, model: AppointmentModel | None = None) -> AppointmentModel:
    """Copy ``appointment`` into ``model`` (or a new model) and return it."""
    target = model if model is not None else AppointmentModel(id=appointment.id)
    target.provider_id = appointment.provider_id
    target.patient_name = appointment.patient.name
    target.patient_email = appointment.patient.email
    target.starts_at = _utc(appointment.time_slot.starts_at)
    target.ends_at = _utc(appointment.time_slot.ends_at)
    target.status = appointment.status.value
    target.reason = appointment.reason
    target.created_at = _utc(appointment.created_at)
    target.updated_at = _utc(appointment.updated_at)
    return target
