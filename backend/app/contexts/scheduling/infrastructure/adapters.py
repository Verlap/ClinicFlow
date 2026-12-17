"""Implementation of ``ProviderGateway`` over the ``providers`` context's application layer.

This is the only module of ``scheduling`` (with ``dependencies.py``) that imports
``providers``, and only its application layer (use case, query) and repository: never its
domain, ORM models or tables. "Not found" is recognised through the shared kernel's
``EntityNotFoundError``, the only not-found error ``GetProvider`` raises. ``providers`` types
do not leave this module; they are translated into ``scheduling``'s own ``ProviderSnapshot``
and ``WorkingWindow``.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.contexts.providers.application.queries import GetProviderQuery
from app.contexts.providers.application.use_cases import GetProvider, ListProviderIdsByName
from app.contexts.providers.infrastructure.repositories import SqlAlchemyProviderRepository
from app.contexts.scheduling.application.ports import ProviderSnapshot, WorkingWindow
from app.shared.domain.exceptions import EntityNotFoundError


class ProvidersProviderGateway:
    """Reads providers through ``providers``' use cases within the request's session."""

    def __init__(self, session: AsyncSession) -> None:
        repository = SqlAlchemyProviderRepository(session)
        self._get_provider = GetProvider(repository)
        self._list_ids_by_name = ListProviderIdsByName(repository)

    async def get_snapshot(self, provider_id: UUID) -> ProviderSnapshot | None:
        try:
            provider = await self._get_provider.execute(GetProviderQuery(provider_id=provider_id))
        except EntityNotFoundError:
            # "Does not exist" is an answer of the port, not an error: the use case decides.
            return None
        return ProviderSnapshot(
            id=provider.id,
            is_active=provider.is_active,
            timezone=provider.timezone,
            working_windows=tuple(
                WorkingWindow(
                    weekday=block.weekday, start_time=block.start_time, end_time=block.end_time
                )
                for block in provider.working_blocks
            ),
        )

    async def list_ids_by_name(self) -> tuple[UUID, ...]:
        return await self._list_ids_by_name.execute()
