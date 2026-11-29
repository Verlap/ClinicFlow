"""The demo seed against the real database: valid data and idempotent runs."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.scripts.seed import APPOINTMENTS, PROVIDERS, seed, upcoming_workdays
from tests.unit.fakes import FixedClock

# Wednesday 2030-01-09 15:00 UTC (10:00 in America/Bogota).
NOW = datetime(2030, 1, 9, 15, 0, tzinfo=UTC)


async def _count(engine: AsyncEngine, table: str) -> int:
    async with engine.connect() as connection:
        result = await connection.execute(text(f"SELECT count(*) FROM {table}"))
        return int(result.scalar_one())


async def _run(factory: async_sessionmaker[AsyncSession], clock: FixedClock) -> None:
    async with factory() as session:
        await seed(session, clock)


async def test_seed_creates_providers_and_future_appointments(
    engine: AsyncEngine, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    async with session_factory() as session:
        report = await seed(session, FixedClock(NOW))

    assert report.providers_created == len(PROVIDERS) == 5
    assert report.appointments_created == len(APPOINTMENTS) == 12
    assert await _count(engine, "providers") == 5
    assert await _count(engine, "provider_working_blocks") > 0
    async with engine.connect() as connection:
        rows = await connection.execute(
            text("SELECT min(starts_at), count(DISTINCT status) FROM appointments")
        )
        earliest, statuses = rows.one()
    assert earliest > NOW
    assert statuses == 3


async def test_seed_twice_on_the_same_day_adds_nothing(
    engine: AsyncEngine, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    clock = FixedClock(NOW)
    await _run(session_factory, clock)

    async with session_factory() as session:
        report = await seed(session, clock)

    assert report.providers_created == 0
    assert report.appointments_created == 0
    assert await _count(engine, "appointments") == len(APPOINTMENTS)


async def test_seed_on_later_days_never_double_books(
    engine: AsyncEngine, session_factory: async_sessionmaker[AsyncSession]
) -> None:
    clock = FixedClock(NOW)
    for _ in range(4):
        await _run(session_factory, clock)
        clock.advance(timedelta(days=1))

    assert await _count(engine, "providers") == 5
    # The exclusion constraint would have failed the run if two active ones overlapped.
    assert await _count(engine, "appointments") >= len(APPOINTMENTS)


def test_upcoming_workdays_has_five_weekdays_after_today() -> None:
    days = upcoming_workdays(date(2030, 1, 11))  # Friday

    assert days == [date(2030, 1, d) for d in (14, 15, 16, 17, 18)]
