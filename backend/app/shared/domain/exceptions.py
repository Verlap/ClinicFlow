"""Base domain errors shared by every bounded context.

Each subclass declares a stable ``code`` that the presentation layer exposes in the
HTTP error response (see ``docs/04-api-contract.md``).
"""


class DomainError(Exception):
    """Base of all business-rule errors."""

    code: str = "domain_error"

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class EntityNotFoundError(DomainError):
    code = "not_found"


class BusinessRuleViolation(DomainError):  # noqa: N818 - name fixed by docs/02
    code = "business_rule_violation"


class ConflictError(DomainError):
    code = "conflict"
