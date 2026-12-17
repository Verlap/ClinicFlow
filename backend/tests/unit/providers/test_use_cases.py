"""Write and read use cases of ``providers`` (everything except availability)."""

from datetime import UTC, datetime, time, timedelta
from uuid import UUID, uuid4

import pytest

from app.contexts.providers.application.commands import (
    ChangeProviderStatusCommand,
    RegisterProviderCommand,
    ReplaceProviderScheduleCommand,
    WorkingBlockData,
)
from app.contexts.providers.application.queries import GetProviderQuery, ListProvidersQuery
from app.contexts.providers.application.use_cases import (
    ChangeProviderStatus,
    GetProvider,
    ListProviderIdsByName,
    ListProviders,
    RegisterProvider,
    ReplaceProviderSchedule,
)
from app.contexts.providers.domain.entities import DEFAULT_TIMEZONE, Provider
from app.contexts.providers.domain.exceptions import (
    InvalidPaginationError,
    InvalidProviderDataError,
    InvalidWorkingBlockError,
    OverlappingWorkingBlocksError,
    ProviderNotFoundError,
)
from app.contexts.providers.domain.repositories import ProviderSortField
from app.contexts.providers.domain.value_objects import Specialty, WorkingBlock
from app.shared.domain.sorting import SortDirection
from tests.unit.fakes import FakeUnitOfWork, FixedClock
from tests.unit.providers.fakes import InMemoryProviderRepository

NOW = datetime(2026, 11, 28, 15, tzinfo=UTC)
MONDAY_MORNING = WorkingBlockData(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
MONDAY_AFTERNOON = WorkingBlockData(
    weekday=0, start_time=time(14), end_time=time(18), slot_minutes=30
)


def to_block(data: WorkingBlockData) -> WorkingBlock:
    return WorkingBlock(
        weekday=data.weekday,
        start_time=data.start_time,
        end_time=data.end_time,
        slot_minutes=data.slot_minutes,
    )


def make_provider(
    full_name: str = "Laura Gómez",
    specialty: str = "Medicina general",
    *,
    is_active: bool = True,
    provider_id: UUID | None = None,
) -> Provider:
    provider = Provider.register(
        full_name=full_name,
        specialty=Specialty(specialty),
        timezone="America/Bogota",
        working_blocks=(to_block(MONDAY_MORNING),),
        now=NOW,
    )
    if provider_id is not None:
        provider.id = provider_id
    if not is_active:
        provider.deactivate()
    return provider


@pytest.fixture
def repository() -> InMemoryProviderRepository:
    return InMemoryProviderRepository()


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


class TestRegisterProvider:
    @pytest.fixture
    def use_case(
        self, repository: InMemoryProviderRepository, uow: FakeUnitOfWork, clock: FixedClock
    ) -> RegisterProvider:
        return RegisterProvider(repository, uow, clock)

    async def test_registers_and_commits_once(
        self,
        use_case: RegisterProvider,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = await use_case.execute(
            RegisterProviderCommand(
                full_name="  Laura   Gómez ",
                specialty=" Medicina  general ",
                timezone="America/Bogota",
                working_blocks=(MONDAY_AFTERNOON, MONDAY_MORNING),
            )
        )
        assert provider.full_name == "Laura Gómez"
        assert provider.specialty == Specialty("Medicina general")
        assert provider.timezone == "America/Bogota"
        assert provider.is_active is True
        assert provider.created_at == NOW
        assert provider.working_blocks == (to_block(MONDAY_MORNING), to_block(MONDAY_AFTERNOON))
        assert repository.added == [provider]
        assert await repository.get(provider.id) is provider
        assert uow.commits == 1
        assert uow.rollbacks == 0

    async def test_created_at_comes_from_clock(
        self, use_case: RegisterProvider, clock: FixedClock
    ) -> None:
        clock.advance(timedelta(hours=2))
        provider = await use_case.execute(
            RegisterProviderCommand(full_name="Laura Gómez", specialty="Medicina general")
        )
        assert provider.created_at == NOW + timedelta(hours=2)

    async def test_defaults_to_bogota_and_empty_schedule(self, use_case: RegisterProvider) -> None:
        provider = await use_case.execute(
            RegisterProviderCommand(full_name="Laura Gómez", specialty="Medicina general")
        )
        assert provider.timezone == DEFAULT_TIMEZONE
        assert provider.working_blocks == ()

    @pytest.mark.parametrize(
        ("command", "error"),
        [
            (
                RegisterProviderCommand(full_name="L", specialty="Medicina general"),
                InvalidProviderDataError,
            ),
            (
                RegisterProviderCommand(full_name="Laura Gómez", specialty="M"),
                InvalidProviderDataError,
            ),
            (
                RegisterProviderCommand(
                    full_name="Laura Gómez", specialty="Medicina general", timezone="Nowhere/X"
                ),
                InvalidProviderDataError,
            ),
            (
                RegisterProviderCommand(
                    full_name="Laura Gómez",
                    specialty="Medicina general",
                    working_blocks=(
                        WorkingBlockData(
                            weekday=7, start_time=time(8), end_time=time(9), slot_minutes=30
                        ),
                    ),
                ),
                InvalidWorkingBlockError,
            ),
            (
                RegisterProviderCommand(
                    full_name="Laura Gómez",
                    specialty="Medicina general",
                    working_blocks=(
                        MONDAY_MORNING,
                        WorkingBlockData(
                            weekday=0, start_time=time(11), end_time=time(13), slot_minutes=30
                        ),
                    ),
                ),
                OverlappingWorkingBlocksError,
            ),
        ],
        ids=["full_name", "specialty", "timezone", "block", "overlap"],
    )
    async def test_invalid_data_does_not_persist_nor_commit(
        self,
        use_case: RegisterProvider,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
        command: RegisterProviderCommand,
        error: type[Exception],
    ) -> None:
        with pytest.raises(error):
            await use_case.execute(command)
        assert repository.added == []
        assert uow.commits == 0


class TestGetProvider:
    async def test_returns_existing_provider(self, repository: InMemoryProviderRepository) -> None:
        provider = make_provider()
        await repository.add(provider)
        assert await GetProvider(repository).execute(GetProviderQuery(provider.id)) is provider

    async def test_returns_inactive_provider_too(
        self, repository: InMemoryProviderRepository
    ) -> None:
        provider = make_provider(is_active=False)
        await repository.add(provider)
        assert await GetProvider(repository).execute(GetProviderQuery(provider.id)) is provider

    async def test_unknown_provider(self, repository: InMemoryProviderRepository) -> None:
        missing = uuid4()
        with pytest.raises(ProviderNotFoundError) as exc_info:
            await GetProvider(repository).execute(GetProviderQuery(missing))
        assert exc_info.value.code == "not_found"
        assert str(missing) in exc_info.value.message


class TestReplaceProviderSchedule:
    @pytest.fixture
    def use_case(
        self, repository: InMemoryProviderRepository, uow: FakeUnitOfWork
    ) -> ReplaceProviderSchedule:
        return ReplaceProviderSchedule(repository, uow)

    async def test_replaces_schedule_and_commits_once(
        self,
        use_case: ReplaceProviderSchedule,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = make_provider()
        await repository.add(provider)
        friday = WorkingBlockData(weekday=4, start_time=time(7), end_time=time(11), slot_minutes=20)

        updated = await use_case.execute(
            ReplaceProviderScheduleCommand(provider_id=provider.id, working_blocks=(friday,))
        )

        assert updated is provider
        assert updated.working_blocks == (to_block(friday),)
        assert repository.updated == [provider]
        assert uow.commits == 1

    async def test_can_clear_schedule(
        self,
        use_case: ReplaceProviderSchedule,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = make_provider()
        await repository.add(provider)
        updated = await use_case.execute(
            ReplaceProviderScheduleCommand(provider_id=provider.id, working_blocks=())
        )
        assert updated.working_blocks == ()
        assert uow.commits == 1

    async def test_unknown_provider(
        self, use_case: ReplaceProviderSchedule, uow: FakeUnitOfWork
    ) -> None:
        with pytest.raises(ProviderNotFoundError):
            await use_case.execute(
                ReplaceProviderScheduleCommand(provider_id=uuid4(), working_blocks=())
            )
        assert uow.commits == 0

    async def test_overlap_keeps_previous_schedule_and_does_not_commit(
        self,
        use_case: ReplaceProviderSchedule,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = make_provider()
        await repository.add(provider)
        overlapping = WorkingBlockData(
            weekday=0, start_time=time(9), end_time=time(10), slot_minutes=15
        )
        with pytest.raises(OverlappingWorkingBlocksError):
            await use_case.execute(
                ReplaceProviderScheduleCommand(
                    provider_id=provider.id, working_blocks=(MONDAY_MORNING, overlapping)
                )
            )
        assert provider.working_blocks == (to_block(MONDAY_MORNING),)
        assert repository.updated == []
        assert uow.commits == 0

    async def test_invalid_block_does_not_commit(
        self,
        use_case: ReplaceProviderSchedule,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = make_provider()
        await repository.add(provider)
        reversed_block = WorkingBlockData(
            weekday=1, start_time=time(12), end_time=time(8), slot_minutes=30
        )
        with pytest.raises(InvalidWorkingBlockError):
            await use_case.execute(
                ReplaceProviderScheduleCommand(
                    provider_id=provider.id, working_blocks=(reversed_block,)
                )
            )
        assert uow.commits == 0


class TestChangeProviderStatus:
    @pytest.fixture
    def use_case(
        self, repository: InMemoryProviderRepository, uow: FakeUnitOfWork
    ) -> ChangeProviderStatus:
        return ChangeProviderStatus(repository, uow)

    async def test_deactivates(
        self,
        use_case: ChangeProviderStatus,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = make_provider()
        await repository.add(provider)
        updated = await use_case.execute(
            ChangeProviderStatusCommand(provider_id=provider.id, is_active=False)
        )
        assert updated.is_active is False
        assert repository.updated == [provider]
        assert uow.commits == 1

    async def test_activates(
        self,
        use_case: ChangeProviderStatus,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = make_provider(is_active=False)
        await repository.add(provider)
        updated = await use_case.execute(
            ChangeProviderStatusCommand(provider_id=provider.id, is_active=True)
        )
        assert updated.is_active is True
        assert uow.commits == 1

    async def test_same_status_is_idempotent(
        self,
        use_case: ChangeProviderStatus,
        repository: InMemoryProviderRepository,
        uow: FakeUnitOfWork,
    ) -> None:
        provider = make_provider()
        await repository.add(provider)
        updated = await use_case.execute(
            ChangeProviderStatusCommand(provider_id=provider.id, is_active=True)
        )
        assert updated.is_active is True
        assert uow.commits == 1

    async def test_unknown_provider(
        self, use_case: ChangeProviderStatus, uow: FakeUnitOfWork
    ) -> None:
        with pytest.raises(ProviderNotFoundError):
            await use_case.execute(
                ChangeProviderStatusCommand(provider_id=uuid4(), is_active=False)
            )
        assert uow.commits == 0


class TestListProvidersQuery:
    def test_defaults_match_contract(self) -> None:
        query = ListProvidersQuery()
        assert (query.specialty, query.active_only, query.limit, query.offset) == (
            None,
            True,
            20,
            0,
        )

    @pytest.mark.parametrize("limit", [1, 100])
    def test_accepts_limit_boundaries(self, limit: int) -> None:
        assert ListProvidersQuery(limit=limit).limit == limit

    @pytest.mark.parametrize("limit", [0, -1, 101])
    def test_rejects_limit_out_of_range(self, limit: int) -> None:
        with pytest.raises(InvalidPaginationError, match="limit") as exc_info:
            ListProvidersQuery(limit=limit)
        assert exc_info.value.code == "validation_error"

    def test_rejects_negative_offset(self) -> None:
        with pytest.raises(InvalidPaginationError, match="offset"):
            ListProvidersQuery(offset=-1)

    def test_specialty_filter_is_normalized(self) -> None:
        assert ListProvidersQuery(specialty="  Medicina   general ").specialty == (
            "Medicina general"
        )

    @pytest.mark.parametrize("specialty", ["", "   "])
    def test_blank_specialty_means_no_filter(self, specialty: str) -> None:
        assert ListProvidersQuery(specialty=specialty).specialty is None


class TestListProviders:
    @pytest.fixture
    async def populated(self, repository: InMemoryProviderRepository) -> list[Provider]:
        providers = [
            make_provider("Carlos Ruiz", "Pediatría"),
            make_provider("ana Torres", "Medicina general"),
            make_provider("Beatriz Díaz", "medicina GENERAL"),
            make_provider("Diego Pardo", "Medicina general", is_active=False),
        ]
        for provider in providers:
            await repository.add(provider)
        return providers

    async def test_default_lists_only_active_sorted_by_name(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        page = await ListProviders(repository).execute(ListProvidersQuery())
        assert [p.full_name for p in page.items] == ["ana Torres", "Beatriz Díaz", "Carlos Ruiz"]
        assert page.total == 3
        assert (page.limit, page.offset) == (20, 0)

    async def test_active_only_false_includes_inactive(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        page = await ListProviders(repository).execute(ListProvidersQuery(active_only=False))
        assert [p.full_name for p in page.items] == [
            "ana Torres",
            "Beatriz Díaz",
            "Carlos Ruiz",
            "Diego Pardo",
        ]
        assert page.total == 4

    async def test_specialty_filter_is_exact_and_case_insensitive(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        page = await ListProviders(repository).execute(
            ListProvidersQuery(specialty=" MEDICINA  general ")
        )
        assert [p.full_name for p in page.items] == ["ana Torres", "Beatriz Díaz"]
        assert page.total == 2

    async def test_specialty_filter_is_not_a_substring_match(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        page = await ListProviders(repository).execute(ListProvidersQuery(specialty="Medicina"))
        assert page.items == ()
        assert page.total == 0

    async def test_combines_specialty_and_inactive(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        page = await ListProviders(repository).execute(
            ListProvidersQuery(specialty="medicina general", active_only=False)
        )
        assert page.total == 3

    async def test_pagination_keeps_total_of_all_matches(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        use_case = ListProviders(repository)
        first = await use_case.execute(ListProvidersQuery(active_only=False, limit=2))
        second = await use_case.execute(ListProvidersQuery(active_only=False, limit=2, offset=2))
        assert [p.full_name for p in first.items] == ["ana Torres", "Beatriz Díaz"]
        assert [p.full_name for p in second.items] == ["Carlos Ruiz", "Diego Pardo"]
        assert first.total == second.total == 4
        assert (second.limit, second.offset) == (2, 2)

    async def test_offset_past_the_end_returns_empty_page(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        page = await ListProviders(repository).execute(ListProvidersQuery(offset=50))
        assert page.items == ()
        assert page.total == 3

    async def test_ties_on_name_are_broken_by_id(
        self, repository: InMemoryProviderRepository
    ) -> None:
        high = make_provider("Laura Gómez", provider_id=UUID(int=2))
        low = make_provider("laura gómez", provider_id=UUID(int=1))
        await repository.add(high)
        await repository.add(low)
        page = await ListProviders(repository).execute(ListProvidersQuery())
        assert [p.id for p in page.items] == [low.id, high.id]

    async def test_sorts_by_the_requested_column_and_direction(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        page = await ListProviders(repository).execute(
            ListProvidersQuery(
                active_only=False,
                sort_by=ProviderSortField.STATUS,
                sort_dir=SortDirection.DESC,
            )
        )
        assert [p.full_name for p in page.items] == [
            "Diego Pardo",
            "ana Torres",
            "Beatriz Díaz",
            "Carlos Ruiz",
        ]

    async def test_ids_by_name_include_inactive_providers(
        self, repository: InMemoryProviderRepository, populated: list[Provider]
    ) -> None:
        carlos, ana, beatriz, diego = populated
        found = await ListProviderIdsByName(repository).execute()
        assert found == (ana.id, beatriz.id, carlos.id, diego.id)

    async def test_empty_repository(self, repository: InMemoryProviderRepository) -> None:
        page = await ListProviders(repository).execute(ListProvidersQuery())
        assert page.items == ()
        assert page.total == 0
