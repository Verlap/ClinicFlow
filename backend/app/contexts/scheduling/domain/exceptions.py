"""Errors of the ``scheduling`` context. Each ``code`` is part of the API contract."""

from app.shared.domain.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    EntityNotFoundError,
)


class AppointmentNotFoundError(EntityNotFoundError):
    pass


class ProviderNotFoundError(EntityNotFoundError):
    pass


class InvalidTimeSlotError(BusinessRuleViolation):
    code = "invalid_time_slot"


class InvalidStatusTransitionError(BusinessRuleViolation):
    code = "invalid_status_transition"


class InvalidPatientDataError(BusinessRuleViolation):
    code = "invalid_patient_data"


class InvalidAppointmentReasonError(BusinessRuleViolation):
    # Backstop for a limit Pydantic enforces first: reuse the contract's code.
    code = "validation_error"


class ProviderUnavailableError(BusinessRuleViolation):
    code = "provider_unavailable"


class OutsideWorkingHoursError(BusinessRuleViolation):
    code = "outside_working_hours"


class SlotOverlapError(ConflictError):
    code = "slot_overlap"
