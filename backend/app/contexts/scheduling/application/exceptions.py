"""Application-level errors of the ``scheduling`` context.

Invalid query parameters (pagination, date filters) are not business rules of the domain, so
they live here. ``InvalidQueryError`` still derives from ``BusinessRuleViolation`` (a
``DomainError``) so the global handlers map it to ``422`` without a special case. In the
HTTP flow Pydantic rejects these values first; this guard protects every other caller of
the use cases, and it reuses the contract's ``validation_error`` code so clients see the
same error either way (same convention as the ``providers`` context).
"""

from app.shared.domain.exceptions import BusinessRuleViolation


class InvalidQueryError(BusinessRuleViolation):
    code = "validation_error"
