"""FastAPI dependencies shared by every context's ``infrastructure/dependencies.py``.

Defined once so tests override them in one place (``app.dependency_overrides``): the
integration tests replace ``get_clock`` with a fixed clock and ``get_session`` with a
session on the test database.
"""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.shared.application.unit_of_work import UnitOfWork
from app.shared.domain.clock import Clock, SystemClock
from app.shared.infrastructure.db import SqlAlchemyUnitOfWork, get_session

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def get_clock() -> Clock:
    return SystemClock()


def get_uow(session: SessionDep) -> UnitOfWork:
    return SqlAlchemyUnitOfWork(session)


ClockDep = Annotated[Clock, Depends(get_clock)]
UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_uow)]
