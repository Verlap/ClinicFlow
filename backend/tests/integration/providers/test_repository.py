"""``SqlAlchemyProviderRepository`` against the real database."""

from datetime import UTC, datetime, time, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.exceptions import ProviderNotFoundError
from app.contexts.providers.domain.value_objects import Specialty, WorkingBlock
from app.contexts.providers.infrastructure.repositories import SqlAlchemyProviderRepository
from tests.integration.helpers import BlockRow, insert_provider

CREATED_AT = datetime(2030, 1, 6, 9, 30, 15, 123456, tzinfo=UTC)
MONDAY_MORNING = WorkingBlock(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
MONDAY_AFTERNOON = WorkingBlock(weekday=0, start_time=time(14), end_time=time(18), slot_minutes=20)
TUESDAY = WorkingBlock(weekday=1, start_time=time(9), end_time=time(13), slot_minutes=15)

SessionFactory = async_sessionmaker[AsyncSession]


def make_provider(
    *,
    full_name: str = "Laura Gómez",
    specialty: str = "Medicina general",
    is_active: bool = True,
    blocks: tuple[WorkingBlock, ...] = (TUESDAY, MONDAY_AFTERNOON, MONDAY_MORNING),
    provider_id: UUID | None = None,
) -> Provider:
    return Provider(
        id=provider_id or uuid4(),
        full_name=full_name,
        specialty=Specialty(specialty),
        timezone="America/Bogota",
        created_at=CREATED_AT,
        is_active=is_active,
        working_blocks=blocks,
    )


async def save(session_factory: SessionFactory, *providers: Provider) -> None:
    async with session_factory() as session:
        repository = SqlAlchemyProviderRepository(session)
        for provider in providers:
            await repository.add(provider)
        await session.commit()


async def load(session_factory: SessionFactory, provider_id: UUID) -> Provider | None:
    async with session_factory() as session:
        return await SqlAlchemyProviderRepository(session).get(provider_id)


async def block_rows(engine: AsyncEngine, provider_id: UUID) -> list[tuple[UUID, int, time]]:
    async with engine.connect() as connection:
        result = await connection.execute(
            text(
                "SELECT id, weekday, start_time FROM provider_working_blocks"
                " WHERE provider_id = :id ORDER BY weekday, start_time"
            ),
            {"id": provider_id},
        )
        return [(row_id, weekday, start) for row_id, weekday, start in result.all()]


async def test_add_then_get_round_trips_the_aggregate(session_factory: SessionFactory) -> None:
    provider = make_provider()

    await save(session_factory, provider)
    loaded = await load(session_factory, provider.id)

    assert loaded == provider
    assert loaded is not None
    assert loaded.working_blocks == (MONDAY_MORNING, MONDAY_AFTERNOON, TUESDAY)
    assert loaded.created_at == CREATED_AT
    assert loaded.created_at.tzinfo is UTC


async def test_add_without_blocks_round_trips_an_empty_schedule(
    session_factory: SessionFactory,
) -> None:
    provider = make_provider(blocks=())

    await save(session_factory, provider)

    loaded = await load(session_factory, provider.id)
    assert loaded is not None
    assert loaded.working_blocks == ()


async def test_get_unknown_id_returns_none(session_factory: SessionFactory) -> None:
    assert await load(session_factory, uuid4()) is None


async def test_get_reads_rows_written_outside_the_orm_and_normalizes_to_utc(
    engine: AsyncEngine, session_factory: SessionFactory
) -> None:
    bogota_created_at = datetime(2030, 1, 6, 7, 0, tzinfo=timezone(timedelta(hours=-5)))
    provider_id = await insert_provider(
        engine,
        blocks=(BlockRow(4, time(14), time(16), 45), BlockRow(0, time(8), time(9), 15)),
        created_at=bogota_created_at,
    )

    loaded = await load(session_factory, provider_id)

    assert loaded is not None
    assert loaded.created_at == datetime(2030, 1, 6, 12, 0, tzinfo=UTC)
    assert loaded.created_at.tzinfo is UTC
    assert loaded.working_blocks == (
        WorkingBlock(weekday=0, start_time=time(8), end_time=time(9), slot_minutes=15),
        WorkingBlock(weekday=4, start_time=time(14), end_time=time(16), slot_minutes=45),
    )


async def test_update_replaces_schedule_rows_and_status(
    engine: AsyncEngine, session_factory: SessionFactory
) -> None:
    provider = make_provider(blocks=(MONDAY_MORNING, MONDAY_AFTERNOON))
    await save(session_factory, provider)
    [(morning_row_id, _, _), (afternoon_row_id, _, _)] = await block_rows(engine, provider.id)

    async with session_factory() as session:
        repository = SqlAlchemyProviderRepository(session)
        stored = await repository.get(provider.id)
        assert stored is not None
        stored.replace_schedule([TUESDAY, MONDAY_MORNING])
        stored.deactivate()
        await repository.update(stored)
        await session.commit()

    loaded = await load(session_factory, provider.id)
    assert loaded is not None
    assert loaded.working_blocks == (MONDAY_MORNING, TUESDAY)
    assert loaded.is_active is False
    rows = await block_rows(engine, provider.id)
    assert [(weekday, start) for _, weekday, start in rows] == [(0, time(8)), (1, time(9))]
    # The unchanged block keeps its row; the removed one is deleted, the new one inserted.
    assert rows[0][0] == morning_row_id
    assert afternoon_row_id not in {row_id for row_id, _, _ in rows}


async def test_update_to_an_empty_schedule_deletes_every_block_row(
    engine: AsyncEngine, session_factory: SessionFactory
) -> None:
    provider = make_provider()
    await save(session_factory, provider)

    async with session_factory() as session:
        repository = SqlAlchemyProviderRepository(session)
        provider.replace_schedule([])
        await repository.update(provider)
        await session.commit()

    assert await block_rows(engine, provider.id) == []
    loaded = await load(session_factory, provider.id)
    assert loaded is not None
    assert loaded.working_blocks == ()


async def test_update_status_only_keeps_block_rows(
    engine: AsyncEngine, session_factory: SessionFactory
) -> None:
    provider = make_provider()
    await save(session_factory, provider)
    before = await block_rows(engine, provider.id)

    async with session_factory() as session:
        provider.deactivate()
        await SqlAlchemyProviderRepository(session).update(provider)
        await session.commit()

    assert await block_rows(engine, provider.id) == before
    loaded = await load(session_factory, provider.id)
    assert loaded is not None
    assert loaded.is_active is False


async def test_update_unknown_provider_raises_not_found(db_session: AsyncSession) -> None:
    with pytest.raises(ProviderNotFoundError):
        await SqlAlchemyProviderRepository(db_session).update(make_provider())


async def test_search_filters_by_specialty_ignoring_case_and_by_status(
    session_factory: SessionFactory,
) -> None:
    general = make_provider(full_name="Ana Ruiz", specialty="Medicina general")
    inactive_general = make_provider(
        full_name="Bruno Díaz", specialty="Medicina General", is_active=False
    )
    pediatrics = make_provider(full_name="Carla Mejía", specialty="Pediatría")
    await save(session_factory, general, inactive_general, pediatrics)

    async with session_factory() as session:
        repository = SqlAlchemyProviderRepository(session)
        active_general = await repository.search(specialty="MEDICINA GENERAL")
        any_general = await repository.search(specialty="medicina general", active_only=False)
        everyone = await repository.search(active_only=False)
        active = await repository.search()
        partial = await repository.search(specialty="Medicina", active_only=False)

    assert active_general == ([general], 1)
    assert any_general == ([general, inactive_general], 2)
    assert everyone == ([general, inactive_general, pediatrics], 3)
    assert active == ([general, pediatrics], 2)
    assert partial == ([], 0)


async def test_search_orders_by_name_ignoring_case_then_by_id(
    session_factory: SessionFactory,
) -> None:
    low_id = UUID("00000000-0000-4000-8000-000000000001")
    high_id = UUID("ffffffff-0000-4000-8000-000000000001")
    beatriz_high = make_provider(full_name="Beatriz Soto", provider_id=high_id)
    beatriz_low = make_provider(full_name="beatriz soto", provider_id=low_id)
    alberto = make_provider(full_name="alberto Ríos")
    carlos = make_provider(full_name="Carlos Vélez")
    await save(session_factory, carlos, beatriz_high, alberto, beatriz_low)

    async with session_factory() as session:
        items, total = await SqlAlchemyProviderRepository(session).search()

    assert [item.id for item in items] == [alberto.id, low_id, high_id, carlos.id]
    assert total == 4


async def test_search_paginates_and_counts_every_match(session_factory: SessionFactory) -> None:
    providers = [make_provider(full_name=f"Profesional {index:02d}") for index in range(5)]
    await save(session_factory, *providers)

    async with session_factory() as session:
        repository = SqlAlchemyProviderRepository(session)
        first = await repository.search(limit=2, offset=0)
        last = await repository.search(limit=2, offset=4)
        beyond = await repository.search(limit=2, offset=10)

    assert first == (providers[:2], 5)
    assert last == (providers[4:], 5)
    assert beyond == ([], 5)


async def test_deleting_a_provider_cascades_to_its_blocks(
    engine: AsyncEngine, session_factory: SessionFactory
) -> None:
    provider = make_provider()
    await save(session_factory, provider)

    async with engine.begin() as connection:
        await connection.execute(text("DELETE FROM providers WHERE id = :id"), {"id": provider.id})

    assert await block_rows(engine, provider.id) == []
