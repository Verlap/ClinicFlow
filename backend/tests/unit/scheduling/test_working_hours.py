"""Rule 6: the slot must fall entirely within one working window, in the provider's zone."""

from datetime import datetime

import pytest

from app.contexts.scheduling.application.working_hours import fits_working_hours
from app.contexts.scheduling.domain.value_objects import TimeSlot
from tests.unit.scheduling.builders import (
    MONDAY,
    TUESDAY,
    bogota,
    local_slot,
    provider_snapshot,
    utc,
    window,
)

DEFAULT = provider_snapshot()  # Mon 08-12 & 14-18, Tue 08-12 (America/Bogota)


@pytest.mark.parametrize(
    "time_slot",
    [
        local_slot(7, (10, 0), (10, 30)),
        local_slot(7, (8, 0), (8, 30)),  # starts exactly at the window start
        local_slot(7, (11, 30), (12, 0)),  # ends exactly at the window end
        local_slot(7, (8, 0), (12, 0)),  # the whole 4 h window
        local_slot(7, (14, 0), (18, 0)),  # second window of the same day
        local_slot(8, (9, 0), (9, 45)),  # Tuesday
    ],
)
def test_slots_inside_a_window_fit(time_slot: TimeSlot) -> None:
    assert fits_working_hours(time_slot, DEFAULT)


@pytest.mark.parametrize(
    "time_slot",
    [
        local_slot(7, (7, 30), (8, 30)),  # starts before the window
        local_slot(7, (7, 59), (8, 29)),  # one minute early
        local_slot(7, (11, 45), (12, 15)),  # ends after the window
        local_slot(7, (11, 31), (12, 1)),  # one minute late
        local_slot(7, (12, 0), (12, 30)),  # in the lunch gap
        local_slot(7, (11, 30), (14, 30)),  # spans two windows and the gap
        local_slot(8, (14, 0), (14, 30)),  # Tuesday afternoon has no window
        local_slot(9, (10, 0), (10, 30)),  # Wednesday has no window
        local_slot(6, (10, 0), (10, 30)),  # Sunday has no window
    ],
)
def test_slots_outside_every_window_do_not_fit(time_slot: TimeSlot) -> None:
    assert not fits_working_hours(time_slot, DEFAULT)


def test_slot_must_fit_within_a_single_window_even_if_windows_touch() -> None:
    provider = provider_snapshot(
        windows=(window(MONDAY, "08:00", "10:00"), window(MONDAY, "10:00", "12:00"))
    )
    assert fits_working_hours(local_slot(7, (9, 30), (10, 0)), provider)
    assert fits_working_hours(local_slot(7, (10, 0), (10, 30)), provider)
    assert not fits_working_hours(local_slot(7, (9, 45), (10, 15)), provider)


def test_inside_hours_in_utc_but_outside_in_local_time_is_rejected() -> None:
    # 08:00-08:30Z looks like working hours in UTC, but it is 03:00-03:30 in Bogota.
    time_slot = TimeSlot(starts_at=utc(7, 8), ends_at=utc(7, 8, 30))
    assert not fits_working_hours(time_slot, DEFAULT)


def test_outside_hours_in_utc_but_inside_in_local_time_is_accepted() -> None:
    # 22:00-22:30Z is outside 08-12/14-18 in UTC terms, but it is 17:00-17:30 in Bogota.
    time_slot = TimeSlot(starts_at=utc(7, 22), ends_at=utc(7, 22, 30))
    assert fits_working_hours(time_slot, DEFAULT)


def test_weekday_is_taken_from_the_local_date() -> None:
    # Tuesday 02:00Z is still Monday 21:00 in Bogota.
    time_slot = TimeSlot(starts_at=utc(8, 2), ends_at=utc(8, 2, 30))
    monday_evening = provider_snapshot(windows=(window(MONDAY, "20:00", "23:00"),))
    tuesday_night = provider_snapshot(windows=(window(TUESDAY, "00:00", "06:00"),))
    assert fits_working_hours(time_slot, monday_evening)
    assert not fits_working_hours(time_slot, tuesday_night)


def test_slot_crossing_local_midnight_is_rejected() -> None:
    provider = provider_snapshot(
        windows=(window(MONDAY, "20:00", "23:59"), window(TUESDAY, "00:00", "02:00"))
    )
    crossing = TimeSlot(starts_at=bogota(7, 23, 45), ends_at=bogota(8, 0, 15))
    assert not fits_working_hours(crossing, provider)


def test_slot_ending_exactly_at_local_midnight_is_rejected() -> None:
    provider = provider_snapshot(windows=(window(MONDAY, "20:00", "23:59"),))
    to_midnight = TimeSlot(starts_at=bogota(7, 23, 30), ends_at=bogota(8, 0, 0))
    assert not fits_working_hours(to_midnight, provider)


def test_midnight_in_utc_is_irrelevant_when_local_day_is_the_same() -> None:
    # 23:30Z Monday -> 00:30Z Tuesday is 18:30-19:30 Monday in Bogota: one local day.
    provider = provider_snapshot(windows=(window(MONDAY, "18:00", "20:00"),))
    time_slot = TimeSlot(starts_at=utc(7, 23, 30), ends_at=utc(8, 0, 30))
    assert fits_working_hours(time_slot, provider)


@pytest.mark.parametrize(
    ("timezone", "starts_at", "expected"),
    [
        # 10:00 local in Madrid (UTC+1 in January) is 09:00Z.
        ("Europe/Madrid", utc(7, 9), True),
        # The same UTC instant is 04:00 in Bogota: outside hours.
        ("America/Bogota", utc(7, 9), False),
        ("UTC", utc(7, 9), True),
    ],
)
def test_each_provider_is_evaluated_in_its_own_timezone(
    timezone: str, starts_at: datetime, expected: bool
) -> None:
    provider = provider_snapshot(timezone=timezone)
    time_slot = TimeSlot(starts_at=starts_at, ends_at=starts_at.replace(minute=30))
    assert fits_working_hours(time_slot, provider) is expected


def test_provider_without_windows_never_fits() -> None:
    provider = provider_snapshot(windows=())
    assert not fits_working_hours(local_slot(7, (10, 0), (10, 30)), provider)
