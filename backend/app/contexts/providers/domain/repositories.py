"""Repository port of the ``providers`` context."""

from typing import Protocol
from uuid import UUID

from app.contexts.providers.domain.entities import Provider


class ProviderRepository(Protocol):
    async def get(self, provider_id: UUID) -> Provider | None: ...

    async def add(self, provider: Provider) -> None: ...

    async def update(self, provider: Provider) -> None: ...

    async def search(
        self,
        *,
        specialty: str | None = None,
        active_only: bool = True,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Provider], int]:
        """Return one page of providers and the total number of matches.

        - ``specialty``: exact match ignoring case (SQL: ``lower(specialty) = lower(:s)``).
        - ``active_only``: when true, only ``is_active`` providers.
        - Ordering: ``lower(full_name)`` ascending, then ``id`` ascending, so pages are
          stable even when two providers share a name.
        """
        ...
