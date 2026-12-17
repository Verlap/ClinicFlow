"""Repository port of the ``providers`` context."""

from enum import StrEnum
from typing import Protocol
from uuid import UUID

from app.contexts.providers.domain.entities import Provider
from app.shared.domain.sorting import SortDirection


class ProviderSortField(StrEnum):
    """Orderings a list of providers supports."""

    FULL_NAME = "full_name"
    SPECIALTY = "specialty"
    TIMEZONE = "timezone"
    SCHEDULE = "schedule"
    STATUS = "status"


class ProviderRepository(Protocol):
    async def get(self, provider_id: UUID) -> Provider | None: ...

    async def add(self, provider: Provider) -> None: ...

    async def update(self, provider: Provider) -> None: ...

    async def search(
        self,
        *,
        specialty: str | None = None,
        active_only: bool = True,
        sort_by: ProviderSortField = ProviderSortField.FULL_NAME,
        sort_dir: SortDirection = SortDirection.ASC,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Provider], int]:
        """Return one page of providers and the total number of matches.

        - ``specialty``: exact match ignoring case (SQL: ``lower(specialty) = lower(:s)``).
        - ``active_only``: when true, only ``is_active`` providers.
        - Ordering: ``sort_by`` in ``sort_dir``, then name and ``id`` ascending, so pages are
          stable even when two providers share a value. Text ignores case and compares digits
          by value (2 before 10). ``SCHEDULE`` compares the first block of the week (weekday,
          then start time), with providers without blocks always last. ``STATUS`` ascending
          puts active providers first.
        """
        ...

    async def list_ids_by_name(self) -> list[UUID]:
        """Ids of every provider, active or not, in the default (name) order of ``search``."""
        ...
