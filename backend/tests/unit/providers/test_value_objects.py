"""Invariants of the ``providers`` value objects: Specialty, WorkingBlock and TimeRange."""

from datetime import UTC, datetime, time, timedelta, timezone

import pytest

from app.contexts.providers.domain.exceptions import (
    InvalidProviderDataError,
    InvalidWorkingBlockError,
)
from app.contexts.providers.domain.value_objects import (
    ALLOWED_SLOT_MINUTES,
    Specialty,
    TimeRange,
    WorkingBlock,
)
from app.shared.domain.exceptions import BusinessRuleViolation


class TestSpecialty:
    def test_trims_and_collapses_internal_whitespace(self) -> None:
        assert Specialty("   Medicina    general \t").value == "Medicina general"

    def test_keeps_original_case(self) -> None:
        assert Specialty("Pediatría").value == "Pediatría"

    def test_str_returns_value(self) -> None:
        assert str(Specialty("Cardiología")) == "Cardiología"

    @pytest.mark.parametrize("length", [2, 80])
    def test_accepts_length_boundaries(self, length: int) -> None:
        assert len(Specialty("a" * length).value) == length

    @pytest.mark.parametrize("raw", ["", "   ", "a", " a ", "a" * 81])
    def test_rejects_out_of_range_length(self, raw: str) -> None:
        with pytest.raises(InvalidProviderDataError) as exc_info:
            Specialty(raw)
        assert exc_info.value.code == "validation_error"
        assert "especialidad" in exc_info.value.message

    def test_length_is_measured_after_normalization(self) -> None:
        # 80 visible characters padded with spaces are still valid.
        assert Specialty("  " + "b" * 80 + "  ").value == "b" * 80

    def test_equal_by_value(self) -> None:
        assert Specialty("Medicina  general") == Specialty("Medicina general")


class TestWorkingBlock:
    def test_valid_block_keeps_its_values(self) -> None:
        block = WorkingBlock(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
        assert (block.weekday, block.start_time, block.end_time, block.slot_minutes) == (
            0,
            time(8),
            time(12),
            30,
        )

    def test_is_immutable(self) -> None:
        block = WorkingBlock(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
        with pytest.raises(AttributeError):
            block.weekday = 1  # type: ignore[misc]  # frozen dataclass: assignment must fail

    @pytest.mark.parametrize("weekday", [0, 6])
    def test_accepts_weekday_boundaries(self, weekday: int) -> None:
        block = WorkingBlock(weekday=weekday, start_time=time(8), end_time=time(9), slot_minutes=15)
        assert block.weekday == weekday

    @pytest.mark.parametrize("weekday", [-1, 7])
    def test_rejects_weekday_out_of_range(self, weekday: int) -> None:
        with pytest.raises(InvalidWorkingBlockError) as exc_info:
            WorkingBlock(weekday=weekday, start_time=time(8), end_time=time(9), slot_minutes=15)
        assert exc_info.value.code == "validation_error"

    @pytest.mark.parametrize("slot_minutes", sorted(ALLOWED_SLOT_MINUTES))
    def test_accepts_every_allowed_slot_length(self, slot_minutes: int) -> None:
        block = WorkingBlock(
            weekday=2, start_time=time(8), end_time=time(12), slot_minutes=slot_minutes
        )
        assert block.slot_minutes == slot_minutes

    def test_allowed_slot_lengths_match_contract(self) -> None:
        assert frozenset({15, 20, 30, 45, 60}) == ALLOWED_SLOT_MINUTES

    @pytest.mark.parametrize("slot_minutes", [0, 10, 25, 90, -30])
    def test_rejects_other_slot_lengths(self, slot_minutes: int) -> None:
        with pytest.raises(InvalidWorkingBlockError):
            WorkingBlock(
                weekday=2, start_time=time(8), end_time=time(12), slot_minutes=slot_minutes
            )

    def test_rejects_equal_start_and_end(self) -> None:
        with pytest.raises(InvalidWorkingBlockError, match="anterior"):
            WorkingBlock(weekday=1, start_time=time(8), end_time=time(8), slot_minutes=30)

    def test_rejects_end_before_start(self) -> None:
        with pytest.raises(InvalidWorkingBlockError):
            WorkingBlock(weekday=1, start_time=time(12), end_time=time(8), slot_minutes=30)

    def test_accepts_one_minute_block(self) -> None:
        block = WorkingBlock(weekday=1, start_time=time(8), end_time=time(8, 1), slot_minutes=15)
        assert block.end_time == time(8, 1)

    def test_rejects_timezone_aware_times(self) -> None:
        with pytest.raises(InvalidWorkingBlockError, match="zona horaria"):
            WorkingBlock(
                weekday=1,
                start_time=time(8, tzinfo=UTC),
                end_time=time(12, tzinfo=UTC),
                slot_minutes=30,
            )

    @pytest.mark.parametrize(
        ("start", "end"),
        [(time(8, 0, 30), time(12)), (time(8), time(12, 0, 0, 1))],
    )
    def test_rejects_seconds_or_microseconds(self, start: time, end: time) -> None:
        with pytest.raises(InvalidWorkingBlockError, match="minutos exactos"):
            WorkingBlock(weekday=1, start_time=start, end_time=end, slot_minutes=30)

    def test_overlaps_same_weekday(self) -> None:
        morning = WorkingBlock(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
        late_morning = WorkingBlock(
            weekday=0, start_time=time(11), end_time=time(13), slot_minutes=30
        )
        assert morning.overlaps(late_morning)
        assert late_morning.overlaps(morning)

    def test_contained_block_overlaps(self) -> None:
        outer = WorkingBlock(weekday=0, start_time=time(8), end_time=time(18), slot_minutes=30)
        inner = WorkingBlock(weekday=0, start_time=time(10), end_time=time(11), slot_minutes=15)
        assert outer.overlaps(inner)
        assert inner.overlaps(outer)

    def test_contiguous_blocks_do_not_overlap(self) -> None:
        morning = WorkingBlock(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
        afternoon = WorkingBlock(weekday=0, start_time=time(12), end_time=time(16), slot_minutes=30)
        assert not morning.overlaps(afternoon)
        assert not afternoon.overlaps(morning)

    def test_same_hours_on_different_weekdays_do_not_overlap(self) -> None:
        monday = WorkingBlock(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
        tuesday = WorkingBlock(weekday=1, start_time=time(8), end_time=time(12), slot_minutes=30)
        assert not monday.overlaps(tuesday)

    def test_errors_are_business_rule_violations(self) -> None:
        assert issubclass(InvalidWorkingBlockError, BusinessRuleViolation)
        assert issubclass(InvalidProviderDataError, BusinessRuleViolation)


class TestTimeRange:
    def test_normalizes_to_utc(self) -> None:
        bogota = timezone(timedelta(hours=-5))
        time_range = TimeRange(
            starts_at=datetime(2026, 12, 2, 8, tzinfo=bogota),
            ends_at=datetime(2026, 12, 2, 8, 30, tzinfo=bogota),
        )
        assert time_range.starts_at == datetime(2026, 12, 2, 13, tzinfo=UTC)
        assert time_range.starts_at.tzinfo is UTC
        assert time_range.ends_at.tzinfo is UTC

    def test_rejects_naive_datetimes(self) -> None:
        with pytest.raises(ValueError, match="zona horaria"):
            TimeRange(
                starts_at=datetime(2026, 12, 2, 8),  # noqa: DTZ001 - the naive value is the case under test
                ends_at=datetime(2026, 12, 2, 9, tzinfo=UTC),
            )

    @pytest.mark.parametrize("minutes", [0, -30])
    def test_rejects_empty_or_reversed_ranges(self, minutes: int) -> None:
        start = datetime(2026, 12, 2, 8, tzinfo=UTC)
        with pytest.raises(ValueError, match="posterior"):
            TimeRange(starts_at=start, ends_at=start + timedelta(minutes=minutes))

    def test_overlap_is_half_open(self) -> None:
        base = datetime(2026, 12, 2, 10, tzinfo=UTC)
        first = TimeRange(base, base + timedelta(minutes=30))
        contiguous = TimeRange(base + timedelta(minutes=30), base + timedelta(minutes=60))
        overlapping = TimeRange(base + timedelta(minutes=29), base + timedelta(minutes=60))
        assert not first.overlaps(contiguous)
        assert not contiguous.overlaps(first)
        assert first.overlaps(overlapping)
        assert overlapping.overlaps(first)

    def test_ranges_sort_chronologically(self) -> None:
        base = datetime(2026, 12, 2, 10, tzinfo=UTC)
        later = TimeRange(base + timedelta(hours=1), base + timedelta(hours=2))
        earlier = TimeRange(base, base + timedelta(hours=1))
        assert sorted([later, earlier]) == [earlier, later]
