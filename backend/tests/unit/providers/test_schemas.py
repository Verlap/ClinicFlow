"""Pydantic schemas of ``providers``: ``HH:MM`` times, normalization and UTC output."""

from datetime import UTC, datetime, time, timedelta, timezone
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.contexts.providers.presentation.schemas import (
    ChangeProviderStatusRequest,
    ProviderResponse,
    RegisterProviderRequest,
    ReplaceScheduleRequest,
    TimeSlotResponse,
    WorkingBlockSchema,
)

BLOCK = {"weekday": 0, "start_time": "08:00", "end_time": "12:00", "slot_minutes": 30}


def error_locations(error: ValidationError) -> list[tuple[str | int, ...]]:
    return [tuple(item["loc"]) for item in error.errors()]


def test_working_block_parses_hh_mm_and_serializes_it_back() -> None:
    block = WorkingBlockSchema.model_validate({**BLOCK, "end_time": "23:59"})

    assert block.start_time == time(8)
    assert block.end_time == time(23, 59)
    assert block.model_dump(mode="json") == {**BLOCK, "end_time": "23:59"}
    assert block.model_dump() == {**BLOCK, "start_time": "08:00", "end_time": "23:59"}


def test_working_block_accepts_time_objects_from_the_domain() -> None:
    block = WorkingBlockSchema(weekday=6, start_time=time(7, 5), end_time=time(9), slot_minutes=15)

    assert block.model_dump_json() == (
        '{"weekday":6,"start_time":"07:05","end_time":"09:00","slot_minutes":15}'
    )


@pytest.mark.parametrize(
    "value",
    ["8:00", "08:0", "08:00:00", "08:00:00.5", "24:00", "12:60", "", "0800", "08h00", 800, None],
)
def test_working_block_rejects_times_that_are_not_hh_mm(value: Any) -> None:
    with pytest.raises(ValidationError) as error:
        WorkingBlockSchema.model_validate({**BLOCK, "start_time": value})

    assert error_locations(error.value) == [("start_time",)]


def test_working_block_rejects_time_objects_with_seconds_or_zone() -> None:
    with pytest.raises(ValidationError) as error:
        WorkingBlockSchema(weekday=0, start_time=time(8, 0, 1), end_time=time(9), slot_minutes=30)
    assert error_locations(error.value) == [("start_time",)]

    with pytest.raises(ValidationError) as error:
        WorkingBlockSchema(
            weekday=0, start_time=time(8, tzinfo=UTC), end_time=time(9), slot_minutes=30
        )
    assert error_locations(error.value) == [("start_time",)]


@pytest.mark.parametrize(("start", "end"), [("12:00", "08:00"), ("08:00", "08:00")])
def test_working_block_reports_start_not_before_end_on_end_time(start: str, end: str) -> None:
    with pytest.raises(ValidationError) as error:
        WorkingBlockSchema.model_validate({**BLOCK, "start_time": start, "end_time": end})

    [detail] = error.value.errors()
    assert detail["loc"] == ("end_time",)
    assert "anterior" in detail["msg"]


def test_working_block_does_not_compare_when_start_time_is_invalid() -> None:
    with pytest.raises(ValidationError) as error:
        WorkingBlockSchema.model_validate({**BLOCK, "start_time": "bad", "end_time": "07:00"})

    assert error_locations(error.value) == [("start_time",)]


@pytest.mark.parametrize(
    ("changes", "location"),
    [
        ({"weekday": 7}, ("weekday",)),
        ({"weekday": -1}, ("weekday",)),
        ({"slot_minutes": 25}, ("slot_minutes",)),
        ({"slot_minutes": 0}, ("slot_minutes",)),
    ],
)
def test_working_block_rejects_weekday_and_slot_length(
    changes: dict[str, Any], location: tuple[str]
) -> None:
    with pytest.raises(ValidationError) as error:
        WorkingBlockSchema.model_validate({**BLOCK, **changes})

    assert error_locations(error.value) == [location]


@pytest.mark.parametrize("minutes", [15, 20, 30, 45, 60])
def test_working_block_accepts_every_allowed_slot_length(minutes: int) -> None:
    assert WorkingBlockSchema.model_validate({**BLOCK, "slot_minutes": minutes}).slot_minutes == (
        minutes
    )


def test_register_request_normalizes_text_and_applies_defaults() -> None:
    request = RegisterProviderRequest.model_validate(
        {"full_name": "  Laura \t  Gómez ", "specialty": " Medicina   general"}
    )

    assert request.full_name == "Laura Gómez"
    assert request.specialty == "Medicina general"
    assert request.timezone == "America/Bogota"
    assert request.working_blocks == []


@pytest.mark.parametrize("name", ["America/Bogota", " Europe/Madrid ", "UTC", "Asia/Tokyo"])
def test_register_request_accepts_iana_time_zones(name: str) -> None:
    request = RegisterProviderRequest.model_validate(
        {"full_name": "Ana Ruiz", "specialty": "Pediatría", "timezone": name}
    )

    assert request.timezone == name.strip()


@pytest.mark.parametrize(
    "name", ["America", "Mars/Olympus", "", "   ", "../etc/passwd", "/etc/localtime", "A" * 65]
)
def test_register_request_rejects_invalid_time_zones(name: str) -> None:
    with pytest.raises(ValidationError) as error:
        RegisterProviderRequest.model_validate(
            {"full_name": "Ana Ruiz", "specialty": "Pediatría", "timezone": name}
        )

    [detail] = error.value.errors()
    assert detail["loc"] == ("timezone",)
    assert "IANA" in detail["msg"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("full_name", "A"),
        ("full_name", "  A  "),
        ("full_name", "A" * 121),
        ("full_name", 42),
        ("specialty", "M"),
        ("specialty", "M" * 81),
    ],
)
def test_register_request_validates_text_lengths_after_normalizing(field: str, value: Any) -> None:
    payload: dict[str, Any] = {"full_name": "Ana Ruiz", "specialty": "Pediatría", field: value}

    with pytest.raises(ValidationError) as error:
        RegisterProviderRequest.model_validate(payload)

    assert error_locations(error.value) == [(field,)]


def test_register_request_accepts_the_limits() -> None:
    request = RegisterProviderRequest.model_validate(
        {"full_name": "A" * 120, "specialty": "Mé" + " " * 50 + "d" * 77}
    )

    assert len(request.full_name) == 120
    assert len(request.specialty) == 80


def test_schedule_and_status_requests_require_their_fields() -> None:
    with pytest.raises(ValidationError):
        ReplaceScheduleRequest.model_validate({})
    with pytest.raises(ValidationError):
        ChangeProviderStatusRequest.model_validate({"is_active": "yes"})

    assert ReplaceScheduleRequest.model_validate({"working_blocks": []}).working_blocks == []
    assert ChangeProviderStatusRequest.model_validate({"is_active": False}).is_active is False


def test_responses_render_datetimes_in_utc_with_z() -> None:
    bogota = timezone(timedelta(hours=-5))
    slot = TimeSlotResponse(
        starts_at=datetime(2030, 1, 7, 8, tzinfo=bogota),
        ends_at=datetime(2030, 1, 7, 8, 30, tzinfo=bogota),
    )
    provider = ProviderResponse(
        id=uuid4(),
        full_name="Laura Gómez",
        specialty="Medicina general",
        timezone="America/Bogota",
        is_active=True,
        working_blocks=[],
        created_at=datetime(2026, 11, 28, 10, tzinfo=bogota),
    )

    assert slot.model_dump(mode="json") == {
        "starts_at": "2030-01-07T13:00:00Z",
        "ends_at": "2030-01-07T13:30:00Z",
    }
    assert provider.model_dump(mode="json")["created_at"] == "2026-11-28T15:00:00Z"


def test_responses_reject_naive_datetimes() -> None:
    with pytest.raises(ValidationError):
        TimeSlotResponse(
            starts_at=datetime(2030, 1, 7, 8),  # noqa: DTZ001 - the naive value under test
            ends_at=datetime(2030, 1, 7, 8, 30, tzinfo=UTC),
        )
