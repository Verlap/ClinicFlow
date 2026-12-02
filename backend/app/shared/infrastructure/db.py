"""Database plumbing shared by every bounded context.

- ``Base``: declarative base whose metadata uses a naming convention, so constraint names in
  Alembic migrations are stable (``pk_``, ``fk_``, ``ix_``, ``uq_``, ``ck_``).
- ``create_engine`` / ``create_session_factory``: async engine on asyncpg configured for
  small instances and for the Supabase poolers (see docs/01). asyncpg works with every
  asyncio event loop, including Windows' default ``ProactorEventLoop`` (ADR 0002).
- ``SqlAlchemyUnitOfWork``: the concrete ``UnitOfWork`` used by the use cases.
- ``get_session``: FastAPI dependency that opens one session per request and rolls it back if
  the request raises.

Every context's ORM models subclass ``Base``; repositories receive the request's
``AsyncSession`` and never commit.
"""

from collections.abc import AsyncIterator
from functools import lru_cache
from typing import Any
from uuid import uuid4

from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.shared.config import Settings, get_settings

NAMING_CONVENTION: dict[str, str] = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _unique_statement_name() -> str:
    return f"__asyncpg_{uuid4()}__"


def engine_options(*, disable_prepared_statements: bool = False) -> dict[str, Any]:
    """Engine keyword arguments for small instances and the Supabase poolers (docs/01).

    ``disable_prepared_statements`` is required behind Supabase's Transaction pooler (port
    6543), which does not keep prepared statements between transactions. asyncpg always
    prepares statements, so the caches are turned off and every statement gets a unique name:
    two server connections behind the pooler can never collide on ``__asyncpg_stmt_1__``.
    """
    connect_args: dict[str, Any] = {}
    if disable_prepared_statements:
        connect_args["statement_cache_size"] = 0
        connect_args["prepared_statement_cache_size"] = 0
        connect_args["prepared_statement_name_func"] = _unique_statement_name
    return {
        "pool_pre_ping": True,
        "pool_size": 5,
        "max_overflow": 5,
        "connect_args": connect_args,
    }


def create_engine(url: str, *, disable_prepared_statements: bool = False) -> AsyncEngine:
    """Async engine for ``url`` (``postgresql+asyncpg://...``). Connects lazily."""
    return create_async_engine(
        url, **engine_options(disable_prepared_statements=disable_prepared_statements)
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


def engine_from_settings(settings: Settings) -> AsyncEngine:
    return create_engine(
        settings.DATABASE_URL,
        disable_prepared_statements=settings.DB_DISABLE_PREPARED_STATEMENTS,
    )


@lru_cache
def get_engine() -> AsyncEngine:
    """Process-wide engine built lazily from the settings (no connection until first use)."""
    return engine_from_settings(get_settings())


@lru_cache
def get_session_factory() -> async_sessionmaker[AsyncSession]:
    return create_session_factory(get_engine())


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one ``AsyncSession`` per request.

    Use cases commit through ``SqlAlchemyUnitOfWork``; anything not committed is rolled back
    here, and an exception raised by the endpoint rolls the transaction back explicitly.
    Integration tests override this dependency to point at the test database.
    """
    async with get_session_factory()() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


class SqlAlchemyUnitOfWork:
    """``UnitOfWork`` over the request's session: the only place that commits."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def commit(self) -> None:
        await self._session.commit()

    async def rollback(self) -> None:
        await self._session.rollback()
