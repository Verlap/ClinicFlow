"""FastAPI wiring of the ``providers`` context: repositories, adapters and use cases.

Built on the shared dependencies (``SessionDep``, ``ClockDep``, ``UnitOfWorkDep``), so
tests override ``get_session`` and ``get_clock`` once for the whole app. FastAPI caches
``get_session`` per request: the repository, the busy-slots adapter and the Unit of Work of
one request share one session and one transaction.
"""

from typing import Annotated

from fastapi import Depends

from app.contexts.providers.application.ports import BusySlotsReader
from app.contexts.providers.application.use_cases import (
    ChangeProviderStatus,
    GetProvider,
    GetProviderAvailability,
    ListProviders,
    RegisterProvider,
    ReplaceProviderSchedule,
)
from app.contexts.providers.domain.repositories import ProviderRepository
from app.contexts.providers.infrastructure.adapters import SchedulingBusySlotsReader
from app.contexts.providers.infrastructure.repositories import SqlAlchemyProviderRepository
from app.shared.presentation.dependencies import ClockDep, SessionDep, UnitOfWorkDep


def get_provider_repository(session: SessionDep) -> ProviderRepository:
    return SqlAlchemyProviderRepository(session)


def get_busy_slots_reader(session: SessionDep) -> BusySlotsReader:
    return SchedulingBusySlotsReader(session)


ProviderRepositoryDep = Annotated[ProviderRepository, Depends(get_provider_repository)]
BusySlotsReaderDep = Annotated[BusySlotsReader, Depends(get_busy_slots_reader)]


def get_register_provider_use_case(
    repository: ProviderRepositoryDep, uow: UnitOfWorkDep, clock: ClockDep
) -> RegisterProvider:
    return RegisterProvider(repository, uow, clock)


def get_get_provider_use_case(repository: ProviderRepositoryDep) -> GetProvider:
    return GetProvider(repository)


def get_list_providers_use_case(repository: ProviderRepositoryDep) -> ListProviders:
    return ListProviders(repository)


def get_replace_provider_schedule_use_case(
    repository: ProviderRepositoryDep, uow: UnitOfWorkDep
) -> ReplaceProviderSchedule:
    return ReplaceProviderSchedule(repository, uow)


def get_change_provider_status_use_case(
    repository: ProviderRepositoryDep, uow: UnitOfWorkDep
) -> ChangeProviderStatus:
    return ChangeProviderStatus(repository, uow)


def get_provider_availability_use_case(
    repository: ProviderRepositoryDep, busy_slots: BusySlotsReaderDep, clock: ClockDep
) -> GetProviderAvailability:
    return GetProviderAvailability(repository, busy_slots, clock)
