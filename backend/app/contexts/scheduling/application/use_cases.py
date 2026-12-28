"""Use cases of the ``scheduling`` context.

Each class receives through its constructor only the collaborators it uses. Write use cases
run every check before mutating or persisting anything and commit exactly once at the end;
on any error they raise without committing (the session dependency rolls back).
"""

from datetime import UTC, datetime
from uuid import UUID

from app.contexts.scheduling.application.commands import (
    ChangeAppointmentStatusCommand,
    RescheduleAppointmentCommand,
    ScheduleAppointmentCommand,
)
from app.contexts.scheduling.application.exceptions import InvalidQueryError
from app.contexts.scheduling.application.ports import ProviderGateway, ProviderSnapshot
from app.contexts.scheduling.application.queries import (
    MAX_PAGE_LIMIT,
    AppointmentPage,
    BusySlot,
    GetAppointmentQuery,
    ListAppointmentsQuery,
    ListBusySlotsQuery,
)
from app.contexts.scheduling.application.working_hours import fits_working_hours
from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.exceptions import (
    AppointmentNotFoundError,
    OutsideWorkingHoursError,
    ProviderNotFoundError,
    ProviderUnavailableError,
    SlotOverlapError,
)
from app.contexts.scheduling.domain.repositories import AppointmentRepository, AppointmentSortField
from app.contexts.scheduling.domain.value_objects import PatientContact, TimeSlot, is_aware
from app.shared.application.unit_of_work import UnitOfWork
from app.shared.domain.clock import Clock

# --- Shared steps ---------------------------------------------------------------------------


def _ensure_found(appointment: Appointment | None, appointment_id: UUID) -> Appointment:
    if appointment is None:
        raise AppointmentNotFoundError(f"No existe la cita {appointment_id}.")
    return appointment


async def _load_for_update(repository: AppointmentRepository, appointment_id: UUID) -> Appointment:
    """Load an appointment that will be modified, locked until the transaction ends."""
    return _ensure_found(await repository.get_for_update(appointment_id), appointment_id)


async def _load_bookable_provider(gateway: ProviderGateway, provider_id: UUID) -> ProviderSnapshot:
    """Rules 4 and 5."""
    provider = await gateway.get_snapshot(provider_id)
    if provider is None:
        raise ProviderNotFoundError(f"No existe el profesional {provider_id}.")
    if not provider.is_active:
        raise ProviderUnavailableError("El profesional no está recibiendo citas.")
    return provider


def _ensure_within_working_hours(slot: TimeSlot, provider: ProviderSnapshot) -> None:
    """Rule 6."""
    if not fits_working_hours(slot, provider):
        raise OutsideWorkingHoursError("El horario está fuera de la jornada del profesional.")


async def _ensure_no_overlap(
    repository: AppointmentRepository,
    provider_id: UUID,
    slot: TimeSlot,
    exclude_id: UUID | None = None,
) -> None:
    """Rule 7 (the database exclusion constraint is the final guarantee)."""
    overlapping = await repository.find_overlapping_active(
        provider_id=provider_id,
        starts_at=slot.starts_at,
        ends_at=slot.ends_at,
        exclude_id=exclude_id,
    )
    if overlapping:
        raise SlotOverlapError("El profesional ya tiene una cita activa en ese horario.")


def _aware_utc(moment: datetime, field_name: str) -> datetime:
    if not is_aware(moment):
        raise InvalidQueryError(f"'{field_name}' debe incluir zona horaria.")
    return moment.astimezone(UTC)


def _optional_aware_utc(moment: datetime | None, field_name: str) -> datetime | None:
    return None if moment is None else _aware_utc(moment, field_name)


# --- Commands -------------------------------------------------------------------------------


class ScheduleAppointment:
    def __init__(
        self,
        *,
        repository: AppointmentRepository,
        providers: ProviderGateway,
        uow: UnitOfWork,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._providers = providers
        self._uow = uow
        self._clock = clock

    async def execute(self, cmd: ScheduleAppointmentCommand) -> Appointment:
        # Pure checks first (rules 1-3, patient data, reason), then the other context.
        slot = TimeSlot(starts_at=cmd.starts_at, ends_at=cmd.ends_at)
        appointment = Appointment.schedule(
            provider_id=cmd.provider_id,
            patient=PatientContact(name=cmd.patient_name, email=cmd.patient_email),
            time_slot=slot,
            reason=cmd.reason,
            now=self._clock.now(),
        )
        provider = await _load_bookable_provider(self._providers, cmd.provider_id)
        _ensure_within_working_hours(slot, provider)
        await _ensure_no_overlap(self._repository, cmd.provider_id, slot)

        await self._repository.add(appointment)
        await self._uow.commit()
        return appointment


class RescheduleAppointment:
    def __init__(
        self,
        *,
        repository: AppointmentRepository,
        providers: ProviderGateway,
        uow: UnitOfWork,
        clock: Clock,
    ) -> None:
        self._repository = repository
        self._providers = providers
        self._uow = uow
        self._clock = clock

    async def execute(self, cmd: RescheduleAppointmentCommand) -> Appointment:
        appointment = await _load_for_update(self._repository, cmd.appointment_id)
        new_slot = TimeSlot(starts_at=cmd.starts_at, ends_at=cmd.ends_at)
        now = self._clock.now()
        appointment.ensure_can_reschedule(new_slot, now=now)  # rules 3 and 9
        provider = await _load_bookable_provider(self._providers, appointment.provider_id)
        _ensure_within_working_hours(new_slot, provider)
        await _ensure_no_overlap(
            self._repository, appointment.provider_id, new_slot, exclude_id=appointment.id
        )

        # Every rule passed: only now is the aggregate mutated and persisted.
        appointment.reschedule(new_slot, now=now)
        await self._repository.update(appointment)
        await self._uow.commit()
        return appointment


class ChangeAppointmentStatus:
    def __init__(self, *, repository: AppointmentRepository, uow: UnitOfWork, clock: Clock) -> None:
        self._repository = repository
        self._uow = uow
        self._clock = clock

    async def execute(self, cmd: ChangeAppointmentStatusCommand) -> Appointment:
        appointment = await _load_for_update(self._repository, cmd.appointment_id)
        appointment.change_status(cmd.next_status, now=self._clock.now())  # rule 8
        await self._repository.update(appointment)
        await self._uow.commit()
        return appointment


# --- Queries --------------------------------------------------------------------------------


class GetAppointment:
    def __init__(self, *, repository: AppointmentRepository) -> None:
        self._repository = repository

    async def execute(self, query: GetAppointmentQuery) -> Appointment:
        appointment = await self._repository.get(query.appointment_id)
        return _ensure_found(appointment, query.appointment_id)


class ListAppointments:
    def __init__(self, *, repository: AppointmentRepository, providers: ProviderGateway) -> None:
        self._repository = repository
        self._providers = providers

    async def execute(self, query: ListAppointmentsQuery) -> AppointmentPage:
        if not 1 <= query.limit <= MAX_PAGE_LIMIT:
            raise InvalidQueryError(f"'limit' debe estar entre 1 y {MAX_PAGE_LIMIT}.")
        if query.offset < 0:
            raise InvalidQueryError("'offset' no puede ser negativo.")
        date_from = _optional_aware_utc(query.date_from, "date_from")
        date_to = _optional_aware_utc(query.date_to, "date_to")
        if date_from is not None and date_to is not None and date_from > date_to:
            raise InvalidQueryError("'date_from' no puede ser posterior a 'date_to'.")

        # Provider names live in another context: only their order crosses the boundary.
        provider_order = (
            await self._providers.list_ids_by_name()
            if query.sort_by is AppointmentSortField.PROVIDER_NAME
            else ()
        )
        items, total = await self._repository.search(
            provider_id=query.provider_id,
            status=query.status,
            date_from=date_from,
            date_to=date_to,
            sort_by=query.sort_by,
            sort_dir=query.sort_dir,
            provider_order=provider_order,
            limit=query.limit,
            offset=query.offset,
        )
        return AppointmentPage(
            items=tuple(items), total=total, limit=query.limit, offset=query.offset
        )


class ListBusySlots:
    """Occupied intervals of a provider; consumed by the ``providers`` context's adapter."""

    def __init__(self, *, repository: AppointmentRepository) -> None:
        self._repository = repository

    async def execute(self, query: ListBusySlotsQuery) -> tuple[BusySlot, ...]:
        range_start = _aware_utc(query.range_start, "range_start")
        range_end = _aware_utc(query.range_end, "range_end")
        if range_end <= range_start:
            raise InvalidQueryError("'range_end' debe ser posterior a 'range_start'.")

        appointments = await self._repository.find_overlapping_active(
            provider_id=query.provider_id, starts_at=range_start, ends_at=range_end
        )
        slots = sorted(
            (appointment.time_slot for appointment in appointments),
            key=lambda slot: (slot.starts_at, slot.ends_at),
        )
        return tuple(BusySlot(starts_at=slot.starts_at, ends_at=slot.ends_at) for slot in slots)
