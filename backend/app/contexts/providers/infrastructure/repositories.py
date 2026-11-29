"""SQLAlchemy implementation of ``ProviderRepository``.

Receives the request's ``AsyncSession`` and never commits (the Unit of Work does). ``add``
and ``update`` flush so database errors surface inside the use case, before the commit.

``SqlAlchemyProviderRepository(session)`` is also used by the ``scheduling`` context's
``ProviderGateway`` adapter: keep its name and constructor stable.
"""

from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.exceptions import ProviderNotFoundError
from app.contexts.providers.infrastructure.mappers import apply_to_model, to_domain
from app.contexts.providers.infrastructure.models import ProviderModel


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
            .order_by(func.lower(ProviderModel.full_name), ProviderModel.id)
            .limit(limit)
            .offset(offset)
        )
        return [to_domain(model) for model in models], total or 0
