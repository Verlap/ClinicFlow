from datetime import timedelta
from uuid import UUID

import pytest

from app.contexts.scheduling.domain.entities import MAX_REASON_LENGTH, Appointment
from app.contexts.scheduling.domain.events import (
    AppointmentRescheduled,
    AppointmentScheduled,
    AppointmentStatusChanged,
)
from app.contexts.scheduling.domain.exceptions import (
    InvalidAppointmentReasonError,
    InvalidStatusTransitionError,
    InvalidTimeSlotError,
)
from app.contexts.scheduling.domain.value_objects import (
    AppointmentStatus,
    PatientContact,
    TimeSlot,
)
from tests.unit.scheduling.builders import NOW, PROVIDER_ID, bogota, make_appointment, utc

S = AppointmentStatus
TERMINAL = [S.COMPLETED, S.CANCELLED, S.NO_SHOW]
PATIENT = PatientContact(name="Ana Pérez", email="ana.perez@example.com")
SLOT = TimeSlot(starts_at=bogota(7, 10), ends_at=bogota(7, 10, 30))
NEW_SLOT = TimeSlot(starts_at=bogota(7, 15), ends_at=bogota(7, 15, 30))


def schedule(*, time_slot: TimeSlot = SLOT, reason: str | None = None) -> Appointment:
    return Appointment.schedule(
        provider_id=PROVIDER_ID, patient=PATIENT, time_slot=time_slot, now=NOW, reason=reason
    )


# --- schedule ------------------------------------------------------------------------------


def test_schedule_creates_a_scheduled_appointment() -> None:
    appointment = schedule(reason="Control anual")
    assert isinstance(appointment.id, UUID)
    assert appointment.provider_id == PROVIDER_ID
    assert appointment.patient == PATIENT
    assert appointment.time_slot == SLOT
    assert appointment.status is S.SCHEDULED
    assert appointment.reason == "Control anual"
    assert appointment.created_at == appointment.updated_at == NOW
    assert appointment.allowed_transitions == (S.CONFIRMED, S.CANCELLED, S.NO_SHOW)


def test_schedule_generates_distinct_ids() -> None:
    assert schedule().id != schedule().id


def test_schedule_rejects_a_start_in_the_past() -> None:
    past = TimeSlot(starts_at=NOW - timedelta(minutes=1), ends_at=NOW + timedelta(minutes=29))
    with pytest.raises(InvalidTimeSlotError, match="pasado"):
        schedule(time_slot=past)


def test_schedule_accepts_a_start_exactly_now() -> None:
    now_slot = TimeSlot(starts_at=NOW, ends_at=NOW + timedelta(minutes=30))
    assert schedule(time_slot=now_slot).time_slot.starts_at == NOW


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (None, None),
        ("", None),
        ("   \n\t ", None),
        ("  Control anual \n", "Control anual"),
        ("Dolor\nde cabeza", "Dolor\nde cabeza"),
    ],
)
def test_schedule_trims_the_reason(raw: str | None, expected: str | None) -> None:
    assert schedule(reason=raw).reason == expected


def test_reason_of_max_length_is_accepted_after_trimming() -> None:
    reason = "x" * MAX_REASON_LENGTH
    assert MAX_REASON_LENGTH == 500
    assert schedule(reason=f"   {reason}   ").reason == reason


def test_reason_longer_than_max_length_is_rejected() -> None:
    with pytest.raises(InvalidAppointmentReasonError, match="500") as exc_info:
        schedule(reason="x" * (MAX_REASON_LENGTH + 1))
    assert exc_info.value.code == "validation_error"


# --- reschedule ----------------------------------------------------------------------------


@pytest.mark.parametrize("status", [S.SCHEDULED, S.CONFIRMED])
def test_reschedule_moves_an_active_appointment(status: AppointmentStatus) -> None:
    appointment = make_appointment(status=status)
    later = NOW + timedelta(hours=1)
    appointment.reschedule(NEW_SLOT, now=later)
    assert appointment.time_slot == NEW_SLOT
    assert appointment.status is status
    assert appointment.updated_at == later
    assert appointment.created_at == NOW


@pytest.mark.parametrize("status", TERMINAL)
def test_reschedule_of_a_terminal_appointment_is_rejected(status: AppointmentStatus) -> None:
    appointment = make_appointment(status=status)
    with pytest.raises(InvalidStatusTransitionError, match="reprogramar"):
        appointment.reschedule(NEW_SLOT, now=NOW)
    assert appointment.time_slot != NEW_SLOT
    assert appointment.updated_at == NOW


def test_reschedule_rejects_a_start_in_the_past() -> None:
    appointment = make_appointment(starts_at=bogota(8, 10))
    original = appointment.time_slot
    later = utc(7, 16)
    past_slot = TimeSlot(starts_at=utc(7, 15), ends_at=utc(7, 15, 30))  # starts before later
    with pytest.raises(InvalidTimeSlotError, match="pasado"):
        appointment.reschedule(past_slot, now=later)
    assert appointment.time_slot == original
    assert appointment.updated_at == NOW


def test_ensure_can_reschedule_validates_without_mutating() -> None:
    appointment = make_appointment()
    appointment.ensure_can_reschedule(NEW_SLOT, now=NOW)
    assert appointment.time_slot != NEW_SLOT
    with pytest.raises(InvalidTimeSlotError):
        appointment.ensure_can_reschedule(NEW_SLOT, now=NEW_SLOT.ends_at)


# --- change_status -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (S.SCHEDULED, S.CONFIRMED),
        (S.SCHEDULED, S.CANCELLED),
        (S.SCHEDULED, S.NO_SHOW),
        (S.CONFIRMED, S.COMPLETED),
        (S.CONFIRMED, S.CANCELLED),
        (S.CONFIRMED, S.NO_SHOW),
    ],
)
def test_change_status_applies_valid_transitions(
    current: AppointmentStatus, target: AppointmentStatus
) -> None:
    appointment = make_appointment(status=current)
    later = NOW + timedelta(minutes=5)
    appointment.change_status(target, now=later)
    assert appointment.status is target
    assert appointment.updated_at == later


@pytest.mark.parametrize("current", TERMINAL)
@pytest.mark.parametrize("target", list(AppointmentStatus))
def test_terminal_states_accept_no_transition(
    current: AppointmentStatus, target: AppointmentStatus
) -> None:
    appointment = make_appointment(status=current)
    with pytest.raises(InvalidStatusTransitionError):
        appointment.change_status(target, now=NOW + timedelta(minutes=5))
    assert appointment.status is current
    assert appointment.updated_at == NOW
    assert appointment.allowed_transitions == ()


@pytest.mark.parametrize(
    ("current", "target"),
    [(S.SCHEDULED, S.SCHEDULED), (S.SCHEDULED, S.COMPLETED), (S.CONFIRMED, S.CONFIRMED)],
)
def test_change_status_rejects_invalid_transitions_from_active_states(
    current: AppointmentStatus, target: AppointmentStatus
) -> None:
    appointment = make_appointment(status=current)
    with pytest.raises(InvalidStatusTransitionError):
        appointment.change_status(target, now=NOW)
    assert appointment.status is current


# --- identity and domain events -----------------------------------------------------------


def test_equality_is_by_identity() -> None:
    appointment = make_appointment()
    same_id = make_appointment(status=S.CONFIRMED)
    same_id.id = appointment.id
    assert appointment == same_id
    assert hash(appointment) == hash(same_id)
    assert appointment != make_appointment()
    assert appointment != "not an appointment"


def test_events_are_recorded_and_pulled_once() -> None:
    appointment = schedule()
    appointment.reschedule(NEW_SLOT, now=NOW + timedelta(minutes=1))
    appointment.change_status(S.CONFIRMED, now=NOW + timedelta(minutes=2))

    events = appointment.pull_events()

    assert events == (
        AppointmentScheduled(
            appointment_id=appointment.id,
            occurred_at=NOW,
            provider_id=PROVIDER_ID,
            time_slot=SLOT,
        ),
        AppointmentRescheduled(
            appointment_id=appointment.id,
            occurred_at=NOW + timedelta(minutes=1),
            previous_slot=SLOT,
            new_slot=NEW_SLOT,
        ),
        AppointmentStatusChanged(
            appointment_id=appointment.id,
            occurred_at=NOW + timedelta(minutes=2),
            previous_status=S.SCHEDULED,
            new_status=S.CONFIRMED,
        ),
    )
    assert appointment.pull_events() == ()


def test_reconstituted_appointment_has_no_pending_events() -> None:
    assert make_appointment().pull_events() == ()


def test_failed_operations_record_no_events() -> None:
    appointment = make_appointment(status=S.CANCELLED)
    with pytest.raises(InvalidStatusTransitionError):
        appointment.reschedule(NEW_SLOT, now=NOW)
    with pytest.raises(InvalidStatusTransitionError):
        appointment.change_status(S.CONFIRMED, now=NOW)
    assert appointment.pull_events() == ()
