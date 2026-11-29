"""Rules of the ``Provider`` aggregate: registration, schedule and activation."""

from collections.abc import Sequence
from datetime import UTC, datetime, time, timedelta, timezone
from uuid import UUID

import pytest

from app.contexts.providers.domain.entities import DEFAULT_TIMEZONE, Provider
from app.contexts.providers.domain.exceptions import (
    InvalidProviderDataError,
    OverlappingWorkingBlocksError,
)
from app.contexts.providers.domain.value_objects import Specialty, WorkingBlock
from app.shared.domain.exceptions import BusinessRuleViolation

NOW = datetime(2026, 11, 28, 15, tzinfo=UTC)


def block(weekday: int, start: int, end: int, slot_minutes: int = 30) -> WorkingBlock:
    return WorkingBlock(
        weekday=weekday, start_time=time(start), end_time=time(end), slot_minutes=slot_minutes
    )


def register(
    *,
    full_name: str = "Laura Gómez",
    tz: str = "America/Bogota",
    working_blocks: Sequence[WorkingBlock] = (block(0, 8, 12),),
    now: datetime = NOW,
) -> Provider:
    return Provider.register(
        full_name=full_name,
        specialty=Specialty("Medicina general"),
        timezone=tz,
        working_blocks=working_blocks,
        now=now,
    )


class TestRegister:
    def test_sets_defaults(self) -> None:
        provider = register()
        assert provider.full_name == "Laura Gómez"
        assert provider.specialty == Specialty("Medicina general")
        assert provider.timezone == "America/Bogota"
        assert provider.is_active is True
        assert provider.created_at == NOW
        assert provider.working_blocks == (block(0, 8, 12),)
        assert isinstance(provider.id, UUID)

    def test_generates_distinct_ids(self) -> None:
        assert register().id != register().id

    def test_created_at_is_normalized_to_utc(self) -> None:
        local_now = NOW.astimezone(timezone(timedelta(hours=-5)))
        provider = register(now=local_now)
        assert provider.created_at == NOW
        assert provider.created_at.tzinfo is UTC

    def test_rejects_naive_now(self) -> None:
        with pytest.raises(InvalidProviderDataError, match="zona horaria"):
            register(now=datetime(2026, 11, 28, 15))  # noqa: DTZ001 - naive value under test

    def test_default_timezone_is_bogota(self) -> None:
        assert DEFAULT_TIMEZONE == "America/Bogota"
        provider = Provider.register(
            full_name="Laura Gómez", specialty=Specialty("Medicina general"), now=NOW
        )
        assert provider.timezone == DEFAULT_TIMEZONE

    def test_full_name_is_normalized(self) -> None:
        assert register(full_name="  Laura    Gómez ").full_name == "Laura Gómez"

    @pytest.mark.parametrize("length", [2, 120])
    def test_full_name_length_boundaries(self, length: int) -> None:
        assert len(register(full_name="x" * length).full_name) == length

    @pytest.mark.parametrize("full_name", ["", "   ", "L", "x" * 121])
    def test_rejects_invalid_full_name(self, full_name: str) -> None:
        with pytest.raises(InvalidProviderDataError, match="nombre") as exc_info:
            register(full_name=full_name)
        assert exc_info.value.code == "validation_error"

    @pytest.mark.parametrize("tz", ["America/Bogota", "America/New_York", "Europe/Madrid", "UTC"])
    def test_accepts_iana_timezones(self, tz: str) -> None:
        assert register(tz=tz).timezone == tz

    def test_timezone_is_trimmed(self) -> None:
        assert register(tz="  America/Bogota ").timezone == "America/Bogota"

    @pytest.mark.parametrize(
        "tz",
        ["", "   ", "Mars/Phobos", "america/bogota", "America", "../etc/passwd", "/etc/localtime"],
    )
    def test_rejects_unknown_timezones(self, tz: str) -> None:
        with pytest.raises(InvalidProviderDataError, match="zona horaria") as exc_info:
            register(tz=tz)
        assert exc_info.value.code == "validation_error"

    def test_rejects_timezone_longer_than_column(self) -> None:
        with pytest.raises(InvalidProviderDataError):
            register(tz="A" * 65)

    def test_zone_property_returns_zoneinfo(self) -> None:
        assert register(tz="America/New_York").zone.key == "America/New_York"

    def test_empty_schedule_is_allowed(self) -> None:
        provider = register(working_blocks=())
        assert provider.working_blocks == ()

    def test_blocks_are_sorted_by_weekday_and_start(self) -> None:
        provider = register(working_blocks=[block(2, 8, 12), block(0, 14, 18), block(0, 8, 12)])
        assert provider.working_blocks == (block(0, 8, 12), block(0, 14, 18), block(2, 8, 12))

    def test_rejects_overlapping_blocks_on_same_weekday(self) -> None:
        with pytest.raises(OverlappingWorkingBlocksError) as exc_info:
            register(working_blocks=(block(0, 8, 12), block(0, 11, 13)))
        assert exc_info.value.code == "overlapping_working_blocks"
        assert "lunes" in exc_info.value.message
        assert "08:00-12:00" in exc_info.value.message
        assert "11:00-13:00" in exc_info.value.message

    def test_rejects_duplicate_blocks(self) -> None:
        with pytest.raises(OverlappingWorkingBlocksError):
            register(working_blocks=(block(4, 8, 12), block(4, 8, 12)))

    def test_rejects_block_contained_in_another(self) -> None:
        with pytest.raises(OverlappingWorkingBlocksError, match="domingo"):
            register(working_blocks=(block(6, 8, 18), block(6, 10, 11)))

    def test_detects_overlap_regardless_of_input_order(self) -> None:
        with pytest.raises(OverlappingWorkingBlocksError, match="jueves"):
            register(working_blocks=(block(3, 12, 13), block(1, 8, 9), block(3, 8, 18)))

    def test_contiguous_blocks_on_same_weekday_are_allowed(self) -> None:
        provider = register(working_blocks=(block(0, 12, 16), block(0, 8, 12)))
        assert provider.working_blocks == (block(0, 8, 12), block(0, 12, 16))

    def test_same_hours_on_different_weekdays_are_allowed(self) -> None:
        blocks = tuple(block(weekday, 8, 12) for weekday in range(7))
        assert register(working_blocks=blocks).working_blocks == blocks

    def test_overlap_error_is_business_rule_violation(self) -> None:
        assert issubclass(OverlappingWorkingBlocksError, BusinessRuleViolation)


class TestDirectConstruction:
    """Rebuilding from persistence (``Provider(...)``) enforces the same invariants."""

    def test_rejects_overlapping_blocks(self) -> None:
        with pytest.raises(OverlappingWorkingBlocksError):
            Provider(
                full_name="Laura Gómez",
                specialty=Specialty("Medicina general"),
                timezone="America/Bogota",
                created_at=NOW,
                working_blocks=(block(0, 8, 12), block(0, 9, 10)),
            )

    def test_rejects_unknown_timezone(self) -> None:
        with pytest.raises(InvalidProviderDataError):
            Provider(
                full_name="Laura Gómez",
                specialty=Specialty("Medicina general"),
                timezone="Nowhere/City",
                created_at=NOW,
            )

    def test_keeps_given_id_and_state(self) -> None:
        provider_id = UUID("8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10")
        provider = Provider(
            id=provider_id,
            full_name="Laura Gómez",
            specialty=Specialty("Medicina general"),
            timezone="America/Bogota",
            created_at=NOW,
            is_active=False,
        )
        assert provider.id == provider_id
        assert provider.is_active is False
        assert provider.working_blocks == ()


class TestReplaceSchedule:
    def test_replaces_all_blocks(self) -> None:
        provider = register(working_blocks=(block(0, 8, 12), block(1, 8, 12)))
        provider.replace_schedule([block(4, 14, 18, 20)])
        assert provider.working_blocks == (block(4, 14, 18, 20),)

    def test_accepts_empty_schedule(self) -> None:
        provider = register()
        provider.replace_schedule([])
        assert provider.working_blocks == ()

    def test_sorts_new_blocks(self) -> None:
        provider = register()
        provider.replace_schedule([block(1, 14, 18), block(1, 8, 12)])
        assert provider.working_blocks == (block(1, 8, 12), block(1, 14, 18))

    def test_overlap_leaves_previous_schedule_untouched(self) -> None:
        provider = register(working_blocks=(block(0, 8, 12),))
        with pytest.raises(OverlappingWorkingBlocksError):
            provider.replace_schedule([block(2, 8, 12), block(2, 11, 15)])
        assert provider.working_blocks == (block(0, 8, 12),)

    def test_does_not_keep_reference_to_input_list(self) -> None:
        provider = register(working_blocks=())
        blocks = [block(0, 8, 12)]
        provider.replace_schedule(blocks)
        blocks.append(block(0, 10, 11))
        assert provider.working_blocks == (block(0, 8, 12),)

    def test_blocks_for_weekday(self) -> None:
        provider = register(working_blocks=(block(0, 14, 18), block(0, 8, 12), block(1, 8, 12)))
        assert provider.blocks_for_weekday(0) == (block(0, 8, 12), block(0, 14, 18))
        assert provider.blocks_for_weekday(5) == ()


class TestActivation:
    def test_deactivate(self) -> None:
        provider = register()
        provider.deactivate()
        assert provider.is_active is False

    def test_activate(self) -> None:
        provider = register()
        provider.deactivate()
        provider.activate()
        assert provider.is_active is True

    def test_activation_is_idempotent(self) -> None:
        provider = register()
        provider.activate()
        assert provider.is_active is True
        provider.deactivate()
        provider.deactivate()
        assert provider.is_active is False

    def test_deactivation_keeps_schedule(self) -> None:
        provider = register()
        provider.deactivate()
        assert provider.working_blocks == (block(0, 8, 12),)
