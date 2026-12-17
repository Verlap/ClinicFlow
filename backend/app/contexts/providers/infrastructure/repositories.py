"""SQLAlchemy implementation of ``ProviderRepository``.

Receives the request's ``AsyncSession`` and never commits (the Unit of Work does). ``add``
and ``update`` flush so database errors surface inside the use case, before the commit.

``SqlAlchemyProviderRepository(session)`` is also used by the ``scheduling`` context's
``ProviderGateway`` adapter: keep its name and constructor stable.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Integer, cast, extract, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.exceptions import ProviderNotFoundError
from app.contexts.providers.domain.repositories import ProviderSortField
from app.contexts.providers.infrastructure.mappers import apply_to_model, to_domain
from app.contexts.providers.infrastructure.models import ProviderModel, WorkingBlockModel
from app.shared.domain.sorting import SortDirection
from app.shared.infrastructure.sorting import directed, natural_text

_SECONDS_PER_DAY = 86_400
_BY_NAME = (natural_text(ProviderModel.full_name), ProviderModel.id)


def _first_block_of_the_week() -> ColumnElement[Any]:
    """Seconds from Monday 00:00 to the provider's first block; ``NULL`` without blocks."""
    weekday = cast(WorkingBlockModel.weekday, Integer)
    start = weekday * _SECONDS_PER_DAY + extract("epoch", WorkingBlockModel.start_time)
    return (
        select(func.min(start))
        .where(WorkingBlockModel.provider_id == ProviderModel.id)
        .correlate(ProviderModel)
        .scalar_subquery()
    )


_SORT_EXPRESSIONS: dict[ProviderSortField, ColumnElement[Any]] = {
    ProviderSortField.FULL_NAME: natural_text(ProviderModel.full_name),
    ProviderSortField.SPECIALTY: natural_text(ProviderModel.specialty),
    ProviderSortField.TIMEZONE: natural_text(ProviderModel.timezone),
    ProviderSortField.SCHEDULE: _first_block_of_the_week(),
    # false < true: the negation puts active providers first in ascending order.
    ProviderSortField.STATUS: ~ProviderModel.is_active,
}


class SqlAlchemyProviderRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, provider_id: UUID) -> Provider | None:
        model = await self._session.get(ProviderModel, provider_id)
        return None if model is None else to_domain(model)

    async def add(self, provider: Provider) -> None:
        self._session.add(apply_to_model(provider))
        await self._session.flush()

    async def update(self, provider: Provider) -> None:
        model = await self._session.get(ProviderModel, provider.id)
        if model is None:
            raise ProviderNotFoundError(f"No existe el profesional {provider.id}.")
        apply_to_model(provider, model)
        await self._session.flush()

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
        conditions: list[ColumnElement[Any]] = []
        if specialty is not None:
            conditions.append(func.lower(ProviderModel.specialty) == func.lower(specialty))
        if active_only:
            conditions.append(ProviderModel.is_active.is_(True))

        total = await self._session.scalar(
            select(func.count()).select_from(ProviderModel).where(*conditions)
        )
        models = await self._session.scalars(
            select(ProviderModel)
            .where(*conditions)
            .order_by(directed(_SORT_EXPRESSIONS[sort_by], sort_dir), *_BY_NAME)
            .limit(limit)
            .offset(offset)
        )
        return [to_domain(model) for model in models], total or 0

    async def list_ids_by_name(self) -> list[UUID]:
        return list(await self._session.scalars(select(ProviderModel.id).order_by(*_BY_NAME)))
