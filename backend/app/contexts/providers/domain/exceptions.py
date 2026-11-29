"""Domain errors of the ``providers`` context.

Codes follow ``docs/02-backend-ddd.md`` ("Mapeo de errores") and the 422 code list of
``docs/04-api-contract.md``. Invalid input values reuse ``validation_error``: the API
layer validates the same constraints with Pydantic first, so these domain errors are a
second line of defence and must look the same to clients.
"""

from app.shared.domain.exceptions import BusinessRuleViolation, EntityNotFoundError


class ProviderNotFoundError(EntityNotFoundError):
    pass


class InvalidProviderDataError(BusinessRuleViolation):
    """Invalid ``full_name``, ``specialty``, ``timezone`` or ``created_at``."""

    code = "validation_error"


class InvalidWorkingBlockError(BusinessRuleViolation):
    """A single working block breaks its own invariants (weekday, times, slot length)."""

    code = "validation_error"


class OverlappingWorkingBlocksError(BusinessRuleViolation):
    code = "overlapping_working_blocks"


class InvalidPaginationError(BusinessRuleViolation):
    """``limit`` outside 1-100 or negative ``offset`` in a listing query."""

    code = "validation_error"
