"""Use cases of ``providers``: one class per endpoint of docs/04, dependencies by constructor.

Write use cases commit through the Unit of Work exactly once on success and never on
failure (validation happens before ``repository.add/update``; the session dependency
rolls back on exceptions). Read use cases do not receive a Unit of Work.
"""

from collections.abc import Iterable
from uuid import UUID

from app.contexts.providers.application.commands import (
    ChangeProviderStatusCommand,
    RegisterProviderCommand,
    ReplaceProviderScheduleCommand,
    WorkingBlockData,
)
from app.contexts.providers.application.ports import BusySlotsReader
from app.contexts.providers.application.queries import (
    GetProviderAvailabilityQuery,
    GetProviderQuery,
    ListProvidersQuery,
)
from app.contexts.providers.application.results import ProviderAvailability, ProviderPage
from app.contexts.providers.domain.availability import (
    exclude_unavailable,
    generate_slots,
    local_day_range,
)
from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.exceptions import ProviderNotFoundError
from app.contexts.providers.domain.repositories import ProviderRepository
from app.contexts.providers.domain.value_objects import Specialty, TimeRange, WorkingBlock
from app.shared.application.unit_of_work import UnitOfWork
from app.shared.domain.clock import Clock


def _to_blocks(data: Iterable[WorkingBlockData]) -> list[WorkingBlock]:
    return [
        WorkingBlock(
            weekday=item.weekday,
            start_time=item.start_time,
            end_time=item.end_time,
            slot_minutes=item.slot_minutes,
        )
        for item in data
    ]


async def _get_provider(repository: ProviderRepository, provider_id: UUID) -> Provider:
    provider = await repository.get(provider_id)
    if provider is None:
        raise ProviderNotFoundError(f"No existe el profesional {provider_id}.")
    return provider


class RegisterProvider:
    def __init__(self, repository: ProviderRepository, uow: UnitOfWork, clock: Clock) -> None:
        self._repository = repository
        self._uow = uow
        self._clock = clock

    async def execute(self, cmd: RegisterProviderCommand) -> Provider:
        provider = Provider.register(
            full_name=cmd.full_name,
            specialty=Specialty(cmd.specialty),
            timezone=cmd.timezone,
            working_blocks=_to_blocks(cmd.working_blocks),
            now=self._clock.now(),
        )
        await self._repository.add(provider)
        await self._uow.commit()
        return provider


class GetProvider:
    def __init__(self, repository: ProviderRepository) -> None:
        self._repository = repository

    async def execute(self, query: GetProviderQuery) -> Provider:
        return await _get_provider(self._repository, query.provider_id)


class ListProviders:
    def __init__(self, repository: ProviderRepository) -> None:
        self._repository = repository

    async def execute(self, query: ListProvidersQuery) -> ProviderPage:
        items, total = await self._repository.search(
            specialty=query.specialty,
            active_only=query.active_only,
            sort_by=query.sort_by,
            sort_dir=query.sort_dir,
            limit=query.limit,
            offset=query.offset,
        )
        return ProviderPage(items=tuple(items), total=total, limit=query.limit, offset=query.offset)


class ListProviderIdsByName:
    """Every provider id in name order; lets ``scheduling`` sort its list by provider name."""

    def __init__(self, repository: ProviderRepository) -> None:
        self._repository = repository

    async def execute(self) -> tuple[UUID, ...]:
        return tuple(await self._repository.list_ids_by_name())


class ReplaceProviderSchedule:
    def __init__(self, repository: ProviderRepository, uow: UnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    async def execute(self, cmd: ReplaceProviderScheduleCommand) -> Provider:
        provider = await _get_provider(self._repository, cmd.provider_id)
        provider.replace_schedule(_to_blocks(cmd.working_blocks))
        await self._repository.update(provider)
        await self._uow.commit()
        return provider


class ChangeProviderStatus:
    """Activate or deactivate. Idempotent: setting the current status still succeeds."""

    def __init__(self, repository: ProviderRepository, uow: UnitOfWork) -> None:
        self._repository = repository
        self._uow = uow

    async def execute(self, cmd: ChangeProviderStatusCommand) -> Provider:
        provider = await _get_provider(self._repository, cmd.provider_id)
        if cmd.is_active:
            provider.activate()
        else:
            provider.deactivate()
        await self._repository.update(provider)
        await self._uow.commit()
        return provider


class GetProviderAvailability:
    """docs/02 "Cálculo de disponibilidad", steps 1-7.

    Short-circuits without calling ``BusySlotsReader`` when the provider is inactive or
    has no candidate slots that day (nothing could be excluded anyway).
    """

    def __init__(
        self, repository: ProviderRepository, busy_slots: BusySlotsReader, clock: Clock
    ) -> None:
        self._repository = repository
        self._busy_slots = busy_slots
        self._clock = clock

    async def execute(self, query: GetProviderAvailabilityQuery) -> ProviderAvailability:
        provider = await _get_provider(self._repository, query.provider_id)
        slots: list[TimeRange] = []
        if provider.is_active:
            zone = provider.zone
            candidates = generate_slots(provider.working_blocks, query.on_date, zone)
            if candidates:
                day = local_day_range(query.on_date, zone)
                busy = await self._busy_slots.list_busy_intervals(
                    provider_id=provider.id, starts_at=day.starts_at, ends_at=day.ends_at
                )
                slots = exclude_unavailable(
                    candidates,
                    (TimeRange(starts_at=item.starts_at, ends_at=item.ends_at) for item in busy),
                    self._clock.now(),
                )
        return ProviderAvailability(
            provider_id=provider.id,
            on_date=query.on_date,
            timezone=provider.timezone,
            slots=tuple(slots),
        )
