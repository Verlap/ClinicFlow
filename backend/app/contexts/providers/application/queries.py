"""Inputs of the read use cases."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.contexts.providers.domain.exceptions import InvalidPaginationError
from app.contexts.providers.domain.repositories import ProviderSortField
from app.contexts.providers.domain.value_objects import normalize_spaces
from app.shared.domain.sorting import SortDirection

MIN_LIMIT = 1
MAX_LIMIT = 100
DEFAULT_LIMIT = 20


@dataclass(frozen=True, slots=True)
class GetProviderQuery:
    """``GET /providers/{provider_id}``."""

    provider_id: UUID


@dataclass(frozen=True, slots=True)
class ListProvidersQuery:
    """``GET /providers``.

    ``specialty`` is normalized like ``Specialty`` (trim, collapsed spaces); a blank value
    means no filter. It is not length-validated: an unknown specialty simply matches
    nothing.
    """

    specialty: str | None = None
    active_only: bool = True
    sort_by: ProviderSortField = ProviderSortField.FULL_NAME
    sort_dir: SortDirection = SortDirection.ASC
    limit: int = DEFAULT_LIMIT
    offset: int = 0

    def __post_init__(self) -> None:
        if not MIN_LIMIT <= self.limit <= MAX_LIMIT:
            raise InvalidPaginationError(
                f"El parámetro limit debe estar entre {MIN_LIMIT} y {MAX_LIMIT}."
            )
        if self.offset < 0:
            raise InvalidPaginationError("El parámetro offset no puede ser negativo.")
        if self.specialty is not None:
            object.__setattr__(self, "specialty", normalize_spaces(self.specialty) or None)


@dataclass(frozen=True, slots=True)
class GetProviderAvailabilityQuery:
    """``GET /providers/{provider_id}/availability?date=``; ``on_date`` is provider-local."""

    provider_id: UUID
    on_date: date
