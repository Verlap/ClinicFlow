"""Pure slot generation (``domain/availability.py``): block edges, time zones and DST."""

from datetime import UTC, date, datetime, time, timedelta
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from app.contexts.providers.domain.availability import (
    exclude_unavailable,
    generate_slots,
    local_day_range,
)
from app.contexts.providers.domain.value_objects import TimeRange, WorkingBlock

BOGOTA = ZoneInfo("America/Bogota")
NEW_YORK = ZoneInfo("America/New_York")
WEDNESDAY = date(2026, 12, 2)  # weekday() == 2
SPRING_FORWARD = date(2026, 3, 8)  # Sunday: New York jumps 02:00 EST -> 03:00 EDT
FALL_BACK = date(2026, 11, 1)  # Sunday: New York repeats 01:00-02:00 (EDT, then EST)


def utc(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC)


def block(weekday: int, start: time, end: time, slot_minutes: int = 30) -> WorkingBlock:
    return WorkingBlock(weekday=weekday, start_time=start, end_time=end, slot_minutes=slot_minutes)


def starts(slots: list[TimeRange]) -> list[datetime]:
    return [slot.starts_at for slot in slots]


class TestGenerateSlots:
    def test_drops_trailing_partial_slot(self) -> None:
        slots = generate_slots([block(2, time(8), time(10), 45)], WEDNESDAY, BOGOTA)
        assert slots == [
            TimeRange(utc(WEDNESDAY, 13), utc(WEDNESDAY, 13, 45)),
            TimeRange(utc(WEDNESDAY, 13, 45), utc(WEDNESDAY, 14, 30)),
        ]

    def test_exact_fit_includes_last_slot(self) -> None:
        slots = generate_slots([block(2, time(8), time(10), 30)], WEDNESDAY, BOGOTA)
        assert starts(slots) == [
            utc(WEDNESDAY, 13),
            utc(WEDNESDAY, 13, 30),
            utc(WEDNESDAY, 14),
            utc(WEDNESDAY, 14, 30),
        ]
        assert slots[-1].ends_at == utc(WEDNESDAY, 15)

    def test_block_shorter_than_slot_produces_nothing(self) -> None:
        assert generate_slots([block(2, time(8), time(8, 10), 15)], WEDNESDAY, BOGOTA) == []

    def test_bogota_local_eight_is_thirteen_utc(self) -> None:
        slots = generate_slots([block(2, time(8), time(9), 60)], WEDNESDAY, BOGOTA)
        assert slots == [TimeRange(utc(WEDNESDAY, 13), utc(WEDNESDAY, 14))]
        assert slots[0].starts_at.tzinfo is UTC

    def test_late_block_crosses_utc_midnight(self) -> None:
        slots = generate_slots([block(2, time(20), time(21), 60)], WEDNESDAY, BOGOTA)
        next_day = WEDNESDAY + timedelta(days=1)
        assert slots == [TimeRange(utc(next_day, 1), utc(next_day, 2))]

    def test_multiple_blocks_same_day_are_sorted(self) -> None:
        blocks = [block(2, time(14), time(15), 20), block(2, time(8), time(9), 30)]
        assert starts(generate_slots(blocks, WEDNESDAY, BOGOTA)) == [
            utc(WEDNESDAY, 13),
            utc(WEDNESDAY, 13, 30),
            utc(WEDNESDAY, 19),
            utc(WEDNESDAY, 19, 20),
            utc(WEDNESDAY, 19, 40),
        ]

    def test_ignores_blocks_of_other_weekdays(self) -> None:
        blocks = [block(0, time(8), time(9)), block(3, time(8), time(9))]
        assert generate_slots(blocks, WEDNESDAY, BOGOTA) == []

    def test_no_blocks(self) -> None:
        assert generate_slots([], WEDNESDAY, BOGOTA) == []

    def test_block_ending_at_last_minute_of_day(self) -> None:
        slots = generate_slots([block(2, time(23), time(23, 59), 15)], WEDNESDAY, BOGOTA)
        assert len(slots) == 3
        assert slots[-1].ends_at == utc(WEDNESDAY + timedelta(days=1), 4, 45)

    def test_new_york_regular_winter_offset(self) -> None:
        slots = generate_slots([block(2, time(9), time(10), 60)], WEDNESDAY, NEW_YORK)
        assert slots == [TimeRange(utc(WEDNESDAY, 14), utc(WEDNESDAY, 15))]


class TestDaylightSavingTime:
    """Slots are stepped in real elapsed time between the block's UTC bounds.

    Every slot therefore lasts exactly ``slot_minutes``, slots never overlap, and local
    wall-clock times that do not exist (spring-forward gap) are never offered. A slot is
    kept only if its local start and end fall inside the block's wall-clock window, the
    same predicate ``scheduling`` applies before accepting an appointment.
    """

    def test_spring_forward_skips_the_missing_hour(self) -> None:
        slots = generate_slots([block(6, time(1), time(4), 30)], SPRING_FORWARD, NEW_YORK)
        # 01:00 EST = 06:00Z; 04:00 EDT = 08:00Z: the block lasts two real hours.
        assert slots == [
            TimeRange(utc(SPRING_FORWARD, 6), utc(SPRING_FORWARD, 6, 30)),
            TimeRange(utc(SPRING_FORWARD, 6, 30), utc(SPRING_FORWARD, 7)),
            TimeRange(utc(SPRING_FORWARD, 7), utc(SPRING_FORWARD, 7, 30)),
            TimeRange(utc(SPRING_FORWARD, 7, 30), utc(SPRING_FORWARD, 8)),
        ]
        local_starts = [slot.starts_at.astimezone(NEW_YORK).time() for slot in slots]
        assert local_starts == [time(1), time(1, 30), time(3), time(3, 30)]

    def test_spring_forward_every_slot_has_exact_duration(self) -> None:
        slots = generate_slots([block(6, time(0), time(6), 45)], SPRING_FORWARD, NEW_YORK)
        assert all(slot.ends_at - slot.starts_at == timedelta(minutes=45) for slot in slots)
        # Six local hours minus the skipped one: 300 real minutes -> 6 slots of 45 minutes.
        assert len(slots) == 6

    def test_block_starting_inside_the_gap_uses_the_pre_transition_offset(self) -> None:
        # 02:30 does not exist; with fold=0 it reads as 02:30 EST = 07:30Z = 03:30 EDT.
        slots = generate_slots([block(6, time(2, 30), time(4), 30)], SPRING_FORWARD, NEW_YORK)
        assert slots == [TimeRange(utc(SPRING_FORWARD, 7, 30), utc(SPRING_FORWARD, 8))]

    def test_block_entirely_inside_the_gap_produces_nothing(self) -> None:
        # 02:00-02:45 resolves to 07:00Z-07:45Z, but the only candidate (03:00-03:30 EDT)
        # ends after 02:45 local, so it is outside the block's wall-clock window.
        assert generate_slots([block(6, time(2), time(2, 45), 30)], SPRING_FORWARD, NEW_YORK) == []

    def test_block_ending_inside_the_gap_keeps_only_slots_within_local_window(self) -> None:
        # 02:30 resolves to 07:30Z (03:30 EDT). 01:30 EST -> 03:00 EDT ends after 02:30 local.
        slots = generate_slots([block(6, time(1), time(2, 30), 30)], SPRING_FORWARD, NEW_YORK)
        assert slots == [TimeRange(utc(SPRING_FORWARD, 6), utc(SPRING_FORWARD, 6, 30))]

    def test_fall_back_includes_the_repeated_hour_once_each(self) -> None:
        slots = generate_slots([block(6, time(0), time(3), 60)], FALL_BACK, NEW_YORK)
        # 00:00 EDT = 04:00Z; 03:00 EST = 08:00Z: the block lasts four real hours.
        assert starts(slots) == [
            utc(FALL_BACK, 4),
            utc(FALL_BACK, 5),
            utc(FALL_BACK, 6),
            utc(FALL_BACK, 7),
        ]
        offsets = [slot.starts_at.astimezone(NEW_YORK).utcoffset() for slot in slots]
        assert offsets == [
            timedelta(hours=-4),
            timedelta(hours=-4),
            timedelta(hours=-5),
            timedelta(hours=-5),
        ]

    def test_ambiguous_block_start_uses_first_occurrence(self) -> None:
        # 01:00 happens twice; fold=0 picks the first one (EDT, 05:00Z). The block runs
        # until 03:00 EST (08:00Z): three real hours -> six 30-minute slots.
        slots = generate_slots([block(6, time(1), time(3), 30)], FALL_BACK, NEW_YORK)
        assert starts(slots) == [
            utc(FALL_BACK, 5),
            utc(FALL_BACK, 5, 30),
            utc(FALL_BACK, 6),
            utc(FALL_BACK, 6, 30),
            utc(FALL_BACK, 7),
            utc(FALL_BACK, 7, 30),
        ]

    def test_repeated_local_time_before_block_start_is_not_offered(self) -> None:
        # Block 01:30-02:00 spans 05:30Z (01:30 EDT) to 07:00Z (02:00 EST). The 06:00Z
        # candidate reads 01:00 EST locally, before the block start, so it is dropped:
        # scheduling would reject it as outside working hours.
        slots = generate_slots([block(6, time(1, 30), time(2), 30)], FALL_BACK, NEW_YORK)
        assert starts(slots) == [utc(FALL_BACK, 5, 30), utc(FALL_BACK, 6, 30)]

    def test_slots_never_overlap_on_transition_days(self) -> None:
        for day in (SPRING_FORWARD, FALL_BACK):
            slots = generate_slots([block(6, time(0), time(23, 59), 20)], day, NEW_YORK)
            assert all(a.ends_at <= b.starts_at for a, b in pairwise(slots))


class TestLocalDayRange:
    def test_bogota_day_is_five_to_five_utc(self) -> None:
        assert local_day_range(WEDNESDAY, BOGOTA) == TimeRange(
            utc(WEDNESDAY, 5), utc(WEDNESDAY + timedelta(days=1), 5)
        )

    def test_spring_forward_day_lasts_23_hours(self) -> None:
        day = local_day_range(SPRING_FORWARD, NEW_YORK)
        assert day == TimeRange(utc(SPRING_FORWARD, 5), utc(date(2026, 3, 9), 4))
        assert day.ends_at - day.starts_at == timedelta(hours=23)

    def test_fall_back_day_lasts_25_hours(self) -> None:
        day = local_day_range(FALL_BACK, NEW_YORK)
        assert day == TimeRange(utc(FALL_BACK, 4), utc(date(2026, 11, 2), 5))
        assert day.ends_at - day.starts_at == timedelta(hours=25)

    def test_day_range_contains_every_generated_slot(self) -> None:
        for day, zone in ((WEDNESDAY, BOGOTA), (SPRING_FORWARD, NEW_YORK), (FALL_BACK, NEW_YORK)):
            day_range = local_day_range(day, zone)
            slots = generate_slots([block(day.weekday(), time(0), time(23, 59), 15)], day, zone)
            assert slots[0].starts_at == day_range.starts_at
            assert all(day_range.starts_at <= s.starts_at < day_range.ends_at for s in slots)
            assert all(s.ends_at <= day_range.ends_at for s in slots)


class TestExcludeUnavailable:
    NOW = utc(WEDNESDAY, 0)

    @pytest.fixture
    def candidates(self) -> list[TimeRange]:
        return generate_slots([block(2, time(8), time(10), 30)], WEDNESDAY, BOGOTA)

    def test_without_busy_returns_all(self, candidates: list[TimeRange]) -> None:
        assert exclude_unavailable(candidates, [], self.NOW) == candidates

    def test_excludes_overlapping_but_keeps_contiguous(self, candidates: list[TimeRange]) -> None:
        busy = [TimeRange(utc(WEDNESDAY, 13, 30), utc(WEDNESDAY, 14))]
        assert starts(exclude_unavailable(candidates, busy, self.NOW)) == [
            utc(WEDNESDAY, 13),
            utc(WEDNESDAY, 14),
            utc(WEDNESDAY, 14, 30),
        ]

    def test_partial_overlap_excludes_both_touched_slots(self, candidates: list[TimeRange]) -> None:
        busy = [TimeRange(utc(WEDNESDAY, 13, 15), utc(WEDNESDAY, 13, 45))]
        assert starts(exclude_unavailable(candidates, busy, self.NOW)) == [
            utc(WEDNESDAY, 14),
            utc(WEDNESDAY, 14, 30),
        ]

    def test_busy_touching_block_edges_excludes_nothing(self, candidates: list[TimeRange]) -> None:
        busy = [
            TimeRange(utc(WEDNESDAY, 12), utc(WEDNESDAY, 13)),
            TimeRange(utc(WEDNESDAY, 15), utc(WEDNESDAY, 16)),
        ]
        assert exclude_unavailable(candidates, busy, self.NOW) == candidates

    def test_start_equal_to_now_is_available(self, candidates: list[TimeRange]) -> None:
        assert starts(exclude_unavailable(candidates, [], utc(WEDNESDAY, 13, 30)))[0] == utc(
            WEDNESDAY, 13, 30
        )

    def test_started_slot_is_not_available(self, candidates: list[TimeRange]) -> None:
        now = utc(WEDNESDAY, 13, 30) + timedelta(microseconds=1)
        assert starts(exclude_unavailable(candidates, [], now)) == [
            utc(WEDNESDAY, 14),
            utc(WEDNESDAY, 14, 30),
        ]

    def test_now_in_another_offset_is_compared_as_instant(
        self, candidates: list[TimeRange]
    ) -> None:
        now = datetime(2026, 12, 2, 9, tzinfo=BOGOTA)  # 14:00Z
        assert starts(exclude_unavailable(candidates, [], now)) == [
            utc(WEDNESDAY, 14),
            utc(WEDNESDAY, 14, 30),
        ]

    def test_rejects_naive_now(self, candidates: list[TimeRange]) -> None:
        with pytest.raises(ValueError, match="zona horaria"):
            exclude_unavailable(candidates, [], datetime(2026, 12, 2))  # noqa: DTZ001 - under test

    def test_result_is_sorted_even_if_input_is_not(self, candidates: list[TimeRange]) -> None:
        assert exclude_unavailable(list(reversed(candidates)), [], self.NOW) == candidates
