"""FastAPI wiring of the ``scheduling`` context: repositories, gateway and use cases.

Session, clock and Unit of Work come from ``app.shared.presentation.dependencies`` so tests
override them once for the whole app. FastAPI caches ``get_session`` per request, so the
repository, the gateway to ``providers`` and the Unit of Work share one transaction.
"""

from typing import Annotated

from fastapi import Depends

from app.contexts.scheduling.application.ports import ProviderGateway
from app.contexts.scheduling.application.use_cases import (
    ChangeAppointmentStatus,
    GetAppointment,
    ListAppointments,
    RescheduleAppointment,
    ScheduleAppointment,
)
from app.contexts.scheduling.domain.repositories import AppointmentRepository
from app.contexts.scheduling.infrastructure.adapters import ProvidersProviderGateway
from app.contexts.scheduling.infrastructure.repositories import SqlAlchemyAppointmentRepository
from app.shared.presentation.dependencies import ClockDep, SessionDep, UnitOfWorkDep


def get_appointment_repository(session: SessionDep) -> AppointmentRepository:
    return SqlAlchemyAppointmentRepository(session)


def get_provider_gateway(session: SessionDep) -> ProviderGateway:
    return ProvidersProviderGateway(session)


AppointmentRepositoryDep = Annotated[AppointmentRepository, Depends(get_appointment_repository)]
ProviderGatewayDep = Annotated[ProviderGateway, Depends(get_provider_gateway)]


def get_schedule_appointment_use_case(
    repository: AppointmentRepositoryDep,
    providers: ProviderGatewayDep,
    uow: UnitOfWorkDep,
    clock: ClockDep,
) -> ScheduleAppointment:
    return ScheduleAppointment(repository=repository, providers=providers, uow=uow, clock=clock)


def get_reschedule_appointment_use_case(
    repository: AppointmentRepositoryDep,
    providers: ProviderGatewayDep,
    uow: UnitOfWorkDep,
    clock: ClockDep,
) -> RescheduleAppointment:
    return RescheduleAppointment(repository=repository, providers=providers, uow=uow, clock=clock)


def get_change_appointment_status_use_case(
    repository: AppointmentRepositoryDep, uow: UnitOfWorkDep, clock: ClockDep
) -> ChangeAppointmentStatus:
    return ChangeAppointmentStatus(repository=repository, uow=uow, clock=clock)


def get_get_appointment_use_case(repository: AppointmentRepositoryDep) -> GetAppointment:
    return GetAppointment(repository=repository)


def get_list_appointments_use_case(
    repository: AppointmentRepositoryDep, providers: ProviderGatewayDep
) -> ListAppointments:
    return ListAppointments(repository=repository, providers=providers)
