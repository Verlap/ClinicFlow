"""``GetProviderAvailability``: docs/02 steps 1-7 orchestrated over the fakes."""

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.contexts.providers.application.ports import BusyInterval
from app.contexts.providers.application.queries import GetProviderAvailabilityQuery
from app.contexts.providers.application.use_cases import GetProviderAvailability
from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.exceptions import ProviderNotFoundError
from app.contexts.providers.domain.value_objects import Specialty, TimeRange, WorkingBlock
from tests.unit.fakes import FixedClock
from tests.unit.providers.fakes import (
    BusyRangeRequest,
    FakeBusySlotsReader,
    InMemoryProviderRepository,
)

WEDNESDAY = date(2026, 12, 2)  # weekday() == 2
NOW = datetime(2026, 11, 28, 15, tzinfo=UTC)
SPRING_FORWARD = date(2026, 3, 8)


def utc(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def block(weekday: int, start: time, end: time, slot_minutes: int = 30) -> WorkingBlock:
    return WorkingBlock(weekday=weekday, start_time=start, end_time=end, slot_minutes=slot_minutes)


def make_provider(
    blocks: Sequence[WorkingBlock] = (block(2, time(8), time(10), 30),),
    *,
    tz: str = "America/Bogota",
) -> Provider:
    return Provider.register(
        full_name="Laura Gómez",
        specialty=Specialty("Medicina general"),
        timezone=tz,
        working_blocks=blocks,
        now=datetime(2026, 1, 1, tzinfo=UTC),
    )


class Harness:
    def __init__(self, provider: Provider | None = None, *, now: datetime = NOW) -> None:
        self.repository = InMemoryProviderRepository([provider] if provider is not None else [])
        self.busy = FakeBusySlotsReader()
        self.clock = FixedClock(now)
        self.use_case = GetProviderAvailability(self.repository, self.busy, self.clock)

    async def slots(self, provider: Provider, on_date: date = WEDNESDAY) -> list[TimeRange]:
        result = await self.use_case.execute(
            GetProviderAvailabilityQuery(provider_id=provider.id, on_date=on_date)
        )
        return list(result.slots)


def starts(slots: Sequence[TimeRange]) -> list[datetime]:
    return [slot.starts_at for slot in slots]


async def test_unknown_provider_raises_not_found() -> None:
    harness = Harness()
    with pytest.raises(ProviderNotFoundError) as exc_info:
        await harness.use_case.execute(
            GetProviderAvailabilityQuery(provider_id=uuid4(), on_date=WEDNESDAY)
        )
    assert exc_info.value.code == "not_found"
    assert harness.busy.requests == []


async def test_inactive_provider_returns_empty_without_reading_busy_slots() -> None:
    provider = make_provider()
    provider.deactivate()
    harness = Harness(provider)
    result = await harness.use_case.execute(
        GetProviderAvailabilityQuery(provider_id=provider.id, on_date=WEDNESDAY)
    )
    assert result.slots == ()
    assert result.provider_id == provider.id
    assert harness.busy.requests == []


async def test_result_carries_contract_fields() -> None:
    provider = make_provider()
    harness = Harness(provider)
    result = await harness.use_case.execute(
        GetProviderAvailabilityQuery(provider_id=provider.id, on_date=WEDNESDAY)
    )
    assert result.provider_id == provider.id
    assert result.on_date == WEDNESDAY
    assert result.timezone == "America/Bogota"
    assert isinstance(result.slots, tuple)


async def test_block_edges_with_45_minute_slots() -> None:
    provider = make_provider([block(2, time(8), time(10), 45)])
    assert await Harness(provider).slots(provider) == [
        TimeRange(utc(WEDNESDAY, 13), utc(WEDNESDAY, 13, 45)),
        TimeRange(utc(WEDNESDAY, 13, 45), utc(WEDNESDAY, 14, 30)),
    ]


async def test_bogota_local_eight_is_thirteen_utc() -> None:
    provider = make_provider([block(2, time(8), time(8, 30), 30)])
    slots = await Harness(provider).slots(provider)
    assert slots == [TimeRange(utc(WEDNESDAY, 13), utc(WEDNESDAY, 13, 30))]
    assert all(slot.starts_at.tzinfo is UTC and slot.ends_at.tzinfo is UTC for slot in slots)


async def test_multiple_blocks_are_returned_in_order() -> None:
    provider = make_provider(
        [
            block(2, time(15), time(16), 60),
            block(2, time(8), time(9), 30),
            block(2, time(12), time(13), 20),
        ]
    )
    assert starts(await Harness(provider).slots(provider)) == [
        utc(WEDNESDAY, 13),
        utc(WEDNESDAY, 13, 30),
        utc(WEDNESDAY, 17),
        utc(WEDNESDAY, 17, 20),
        utc(WEDNESDAY, 17, 40),
        utc(WEDNESDAY, 20),
    ]


async def test_no_blocks_that_weekday_returns_empty_without_reading_busy_slots() -> None:
    provider = make_provider([block(0, time(8), time(12))])
    harness = Harness(provider)
    assert await harness.slots(provider) == []
    assert harness.busy.requests == []


async def test_empty_schedule_returns_empty() -> None:
    provider = make_provider([])
    assert await Harness(provider).slots(provider) == []


async def test_requests_busy_intervals_for_the_whole_local_day_in_utc() -> None:
    provider = make_provider()
    harness = Harness(provider)
    await harness.slots(provider)
    assert harness.busy.requests == [
        BusyRangeRequest(
            provider_id=provider.id,
            starts_at=utc(WEDNESDAY, 5),
            ends_at=utc(WEDNESDAY + timedelta(days=1), 5),
        )
    ]


async def test_busy_range_on_dst_day_is_23_hours() -> None:
    provider = make_provider([block(6, time(9), time(10))], tz="America/New_York")
    harness = Harness(provider, now=datetime(2026, 1, 1, tzinfo=UTC))
    await harness.slots(provider, SPRING_FORWARD)
    request = harness.busy.requests[0]
    assert (request.starts_at, request.ends_at) == (
        utc(SPRING_FORWARD, 5),
        utc(date(2026, 3, 9), 4),
    )


async def test_busy_intervals_exclude_overlapping_slots_only() -> None:
    provider = make_provider()  # 08:00-10:00 local, 30 min -> 13:00Z .. 14:30Z
    harness = Harness(provider)
    harness.busy.add(provider.id, BusyInterval(utc(WEDNESDAY, 13, 30), utc(WEDNESDAY, 14)))
    assert starts(await harness.slots(provider)) == [
        utc(WEDNESDAY, 13),
        utc(WEDNESDAY, 14),
        utc(WEDNESDAY, 14, 30),
    ]


async def test_contiguous_busy_intervals_do_not_exclude_neighbours() -> None:
    provider = make_provider()
    harness = Harness(provider)
    harness.busy.add(provider.id, BusyInterval(utc(WEDNESDAY, 12, 30), utc(WEDNESDAY, 13)))
    harness.busy.add(provider.id, BusyInterval(utc(WEDNESDAY, 15), utc(WEDNESDAY, 15, 30)))
    assert len(await harness.slots(provider)) == 4


async def test_busy_interval_spanning_two_slots_excludes_both() -> None:
    provider = make_provider()
    harness = Harness(provider)
    bogota = ZoneInfo("America/Bogota")
    # Given in local offset on purpose: 08:15-08:45 local = 13:15Z-13:45Z.
    harness.busy.add(
        provider.id,
        BusyInterval(
            datetime(2026, 12, 2, 8, 15, tzinfo=bogota),
            datetime(2026, 12, 2, 8, 45, tzinfo=bogota),
        ),
    )
    assert starts(await harness.slots(provider)) == [utc(WEDNESDAY, 14), utc(WEDNESDAY, 14, 30)]


async def test_busy_intervals_of_other_providers_are_ignored() -> None:
    provider = make_provider()
    harness = Harness(provider)
    harness.busy.add(uuid4(), BusyInterval(utc(WEDNESDAY, 13), utc(WEDNESDAY, 15)))
    assert len(await harness.slots(provider)) == 4


async def test_past_slots_are_excluded_and_start_equal_now_is_kept() -> None:
    provider = make_provider()
    harness = Harness(provider, now=utc(WEDNESDAY, 13, 30))
    assert starts(await harness.slots(provider)) == [
        utc(WEDNESDAY, 13, 30),
        utc(WEDNESDAY, 14),
        utc(WEDNESDAY, 14, 30),
    ]
    harness.clock.advance(timedelta(seconds=1))
    assert starts(await harness.slots(provider)) == [utc(WEDNESDAY, 14), utc(WEDNESDAY, 14, 30)]


async def test_slot_in_progress_is_not_available() -> None:
    provider = make_provider()
    harness = Harness(provider, now=utc(WEDNESDAY, 13, 10))
    assert utc(WEDNESDAY, 13) not in starts(await harness.slots(provider))


async def test_past_date_returns_empty() -> None:
    provider = make_provider()
    harness = Harness(provider, now=utc(WEDNESDAY + timedelta(days=1), 12))
    assert await harness.slots(provider) == []


async def test_busy_and_past_combine() -> None:
    provider = make_provider()
    harness = Harness(provider, now=utc(WEDNESDAY, 13, 30))
    harness.busy.add(provider.id, BusyInterval(utc(WEDNESDAY, 14), utc(WEDNESDAY, 14, 30)))
    assert starts(await harness.slots(provider)) == [utc(WEDNESDAY, 13, 30), utc(WEDNESDAY, 14, 30)]


async def test_dst_spring_forward_end_to_end() -> None:
    provider = make_provider([block(6, time(1), time(4), 30)], tz="America/New_York")
    harness = Harness(provider, now=datetime(2026, 1, 1, tzinfo=UTC))
    harness.busy.add(provider.id, BusyInterval(utc(SPRING_FORWARD, 7), utc(SPRING_FORWARD, 7, 30)))
    slots = await harness.slots(provider, SPRING_FORWARD)
    # 01:00 EST, 01:30 EST, [03:00 EDT busy], 03:30 EDT.
    assert starts(slots) == [
        utc(SPRING_FORWARD, 6),
        utc(SPRING_FORWARD, 6, 30),
        utc(SPRING_FORWARD, 7, 30),
    ]
    assert all(slot.ends_at - slot.starts_at == timedelta(minutes=30) for slot in slots)


async def test_does_not_commit_or_mutate_provider() -> None:
    provider = make_provider()
    harness = Harness(provider)
    await harness.slots(provider)
    assert harness.repository.added == []
    assert harness.repository.updated == []
