from datetime import UTC, datetime, timedelta, timezone
from itertools import product

import pytest

from app.contexts.scheduling.domain.exceptions import (
    InvalidPatientDataError,
    InvalidStatusTransitionError,
    InvalidTimeSlotError,
)
from app.contexts.scheduling.domain.value_objects import (
    MAX_APPOINTMENT_DURATION,
    AppointmentStatus,
    PatientContact,
    TimeSlot,
)
from tests.unit.scheduling.builders import bogota, utc

S = AppointmentStatus

VALID_TRANSITIONS = {
    (S.SCHEDULED, S.CONFIRMED),
    (S.SCHEDULED, S.CANCELLED),
    (S.SCHEDULED, S.NO_SHOW),
    (S.CONFIRMED, S.COMPLETED),
    (S.CONFIRMED, S.CANCELLED),
    (S.CONFIRMED, S.NO_SHOW),
}
ALL_PAIRS = list(product(AppointmentStatus, AppointmentStatus))
INVALID_TRANSITIONS = [pair for pair in ALL_PAIRS if pair not in VALID_TRANSITIONS]


def slot(start: datetime, minutes: int) -> TimeSlot:
    return TimeSlot(starts_at=start, ends_at=start + timedelta(minutes=minutes))


# --- TimeSlot: rule 1 (timezone required) -------------------------------------------------


@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        (datetime(2030, 1, 7, 10, 0), utc(7, 11)),  # noqa: DTZ001 - naive on purpose (rule 1)
        (utc(7, 10), datetime(2030, 1, 7, 11, 0)),  # noqa: DTZ001 - naive on purpose (rule 1)
        (datetime(2030, 1, 7, 10, 0), datetime(2030, 1, 7, 11, 0)),  # noqa: DTZ001 - rule 1
    ],
)
def test_time_slot_requires_timezone(starts_at: datetime, ends_at: datetime) -> None:
    with pytest.raises(InvalidTimeSlotError, match="zona horaria") as exc_info:
        TimeSlot(starts_at=starts_at, ends_at=ends_at)
    assert exc_info.value.code == "invalid_time_slot"


# --- TimeSlot: rule 2 (order and maximum duration) ----------------------------------------


@pytest.mark.parametrize("minutes", [0, -30])
def test_time_slot_end_must_be_after_start(minutes: int) -> None:
    with pytest.raises(InvalidTimeSlotError, match="posterior"):
        slot(utc(7, 10), minutes)


def test_time_slot_order_is_checked_after_normalizing_offsets() -> None:
    # 10:00-05:00 is 15:00Z, which is after 14:00Z even though 10 < 14 in wall-clock terms.
    with pytest.raises(InvalidTimeSlotError, match="posterior"):
        TimeSlot(starts_at=bogota(7, 10), ends_at=utc(7, 14))


def test_time_slot_of_exactly_four_hours_is_allowed() -> None:
    four_hours = slot(utc(7, 8), 240)
    assert four_hours.duration == MAX_APPOINTMENT_DURATION == timedelta(hours=4)


def test_time_slot_longer_than_four_hours_is_rejected() -> None:
    with pytest.raises(InvalidTimeSlotError, match="4 horas"):
        slot(utc(7, 8), 241)


def test_time_slot_of_one_minute_is_allowed() -> None:
    assert slot(utc(7, 8), 1).duration == timedelta(minutes=1)


# --- TimeSlot: UTC normalization ----------------------------------------------------------


def test_time_slot_normalizes_to_utc() -> None:
    time_slot = TimeSlot(starts_at=bogota(7, 10), ends_at=bogota(7, 10, 30))
    assert time_slot.starts_at == utc(7, 15)
    assert time_slot.ends_at == utc(7, 15, 30)
    assert time_slot.starts_at.tzinfo is UTC
    assert time_slot.ends_at.tzinfo is UTC


def test_time_slot_accepts_mixed_offsets() -> None:
    plus_two = timezone(timedelta(hours=2))
    time_slot = TimeSlot(
        starts_at=datetime(2030, 1, 7, 17, 0, tzinfo=plus_two), ends_at=bogota(7, 10, 30)
    )
    assert (time_slot.starts_at, time_slot.ends_at) == (utc(7, 15), utc(7, 15, 30))


def test_equal_instants_in_different_zones_are_equal_slots() -> None:
    assert TimeSlot(starts_at=bogota(7, 10), ends_at=bogota(7, 11)) == TimeSlot(
        starts_at=utc(7, 15), ends_at=utc(7, 16)
    )


def test_time_slot_is_immutable() -> None:
    time_slot = slot(utc(7, 10), 30)
    with pytest.raises(AttributeError):
        time_slot.starts_at = utc(7, 11)  # type: ignore[misc]


# --- TimeSlot: overlap on half-open intervals ---------------------------------------------


@pytest.mark.parametrize(
    ("first", "second", "expected"),
    [
        # Contiguous 10:00-10:30 and 10:30-11:00 do not overlap.
        (slot(utc(7, 10), 30), slot(utc(7, 10, 30), 30), False),
        (slot(utc(7, 10, 30), 30), slot(utc(7, 10), 30), False),
        # Fully separated.
        (slot(utc(7, 10), 30), slot(utc(7, 12), 30), False),
        # Identical boundaries.
        (slot(utc(7, 10), 30), slot(utc(7, 10), 30), True),
        # Partial overlap at either end.
        (slot(utc(7, 10), 30), slot(utc(7, 10, 15), 30), True),
        (slot(utc(7, 10, 15), 30), slot(utc(7, 10), 30), True),
        # Overlap of a single minute.
        (slot(utc(7, 10), 30), slot(utc(7, 10, 29), 30), True),
        # Containment, both ways.
        (slot(utc(7, 10), 60), slot(utc(7, 10, 15), 15), True),
        (slot(utc(7, 10, 15), 15), slot(utc(7, 10), 60), True),
        # Same start, different end; same end, different start.
        (slot(utc(7, 10), 30), slot(utc(7, 10), 60), True),
        (slot(utc(7, 10, 30), 30), slot(utc(7, 10), 60), True),
    ],
)
def test_overlaps_uses_half_open_intervals(
    first: TimeSlot, second: TimeSlot, expected: bool
) -> None:
    assert first.overlaps(second) is expected


def test_overlap_compares_instants_not_wall_clock() -> None:
    # 10:00-10:30 Bogota is 15:00-15:30Z.
    assert TimeSlot(starts_at=bogota(7, 10), ends_at=bogota(7, 10, 30)).overlaps(
        slot(utc(7, 15, 15), 30)
    )
    assert not TimeSlot(starts_at=bogota(7, 10), ends_at=bogota(7, 10, 30)).overlaps(
        slot(utc(7, 10), 30)
    )


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        (utc(7, 9, 59), False),
        (utc(7, 10), False),  # starting exactly "now" is not in the past
        (utc(7, 10, 1), True),
        (bogota(7, 5, 1), True),  # 10:01Z expressed in another zone
    ],
)
def test_starts_before(moment: datetime, expected: bool) -> None:
    assert slot(utc(7, 10), 30).starts_before(moment) is expected


# --- AppointmentStatus --------------------------------------------------------------------


@pytest.mark.parametrize(("current", "target"), sorted(VALID_TRANSITIONS))
def test_valid_transitions(current: AppointmentStatus, target: AppointmentStatus) -> None:
    assert current.can_transition_to(target)
    assert current.transition_to(target) is target


@pytest.mark.parametrize(("current", "target"), INVALID_TRANSITIONS)
def test_invalid_transitions(current: AppointmentStatus, target: AppointmentStatus) -> None:
    assert not current.can_transition_to(target)
    with pytest.raises(InvalidStatusTransitionError) as exc_info:
        current.transition_to(target)
    assert exc_info.value.code == "invalid_status_transition"
    assert f"'{current.value}'" in exc_info.value.message
    assert f"'{target.value}'" in exc_info.value.message


def test_transition_matrix_is_complete() -> None:
    assert len(ALL_PAIRS) == 25
    assert len(INVALID_TRANSITIONS) == 19


@pytest.mark.parametrize(
    ("status", "terminal", "blocking"),
    [
        (S.SCHEDULED, False, True),
        (S.CONFIRMED, False, True),
        (S.COMPLETED, True, False),
        (S.CANCELLED, True, False),
        (S.NO_SHOW, True, False),
    ],
)
def test_terminal_and_blocking_flags(
    status: AppointmentStatus, terminal: bool, blocking: bool
) -> None:
    assert status.is_terminal is terminal
    assert status.blocks_schedule is blocking


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (S.SCHEDULED, (S.CONFIRMED, S.CANCELLED, S.NO_SHOW)),
        (S.CONFIRMED, (S.COMPLETED, S.CANCELLED, S.NO_SHOW)),
        (S.COMPLETED, ()),
        (S.CANCELLED, ()),
        (S.NO_SHOW, ()),
    ],
)
def test_allowed_transitions_are_ordered_and_match_the_matrix(
    status: AppointmentStatus, expected: tuple[AppointmentStatus, ...]
) -> None:
    assert status.allowed_transitions == expected
    assert {(status, target) for target in expected} == {
        pair for pair in VALID_TRANSITIONS if pair[0] is status
    }


def test_status_values_match_the_api_contract() -> None:
    assert [status.value for status in AppointmentStatus] == [
        "scheduled",
        "confirmed",
        "completed",
        "cancelled",
        "no_show",
    ]


# --- PatientContact -----------------------------------------------------------------------


def test_patient_contact_normalizes_name_and_email() -> None:
    patient = PatientContact(name="  Ana   María\tPérez ", email="  Ana.Perez@Example.COM ")
    assert patient.name == "Ana María Pérez"
    assert patient.email == "ana.perez@example.com"


@pytest.mark.parametrize("name", ["Al", "x" * 120, "  Al  "])
def test_patient_name_length_boundaries_are_accepted(name: str) -> None:
    assert 2 <= len(PatientContact(name=name, email="a@b.co").name) <= 120


@pytest.mark.parametrize("name", ["", "   ", "A", " A ", "x" * 121])
def test_patient_name_out_of_bounds_is_rejected(name: str) -> None:
    with pytest.raises(InvalidPatientDataError, match="nombre") as exc_info:
        PatientContact(name=name, email="ana@example.com")
    assert exc_info.value.code == "invalid_patient_data"


@pytest.mark.parametrize(
    "email",
    [
        "",
        "   ",
        "ana.example.com",
        "@example.com",
        "ana@",
        "ana@example",
        "ana@.com",
        "ana@example.",
        "ana perez@example.com",
        "ana@exa mple.com",
        "ana@@example.com",
        "a@" + "b" * 175 + ".com",  # 181 characters
    ],
)
def test_invalid_patient_email_is_rejected(email: str) -> None:
    with pytest.raises(InvalidPatientDataError, match="correo"):
        PatientContact(name="Ana Pérez", email=email)


def test_patient_email_of_180_characters_is_accepted() -> None:
    email = "a@" + "b" * 174 + ".com"
    assert len(email) == 180
    assert PatientContact(name="Ana Pérez", email=email).email == email
