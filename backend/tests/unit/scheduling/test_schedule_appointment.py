from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest

from app.contexts.scheduling.application.commands import ScheduleAppointmentCommand
from app.contexts.scheduling.application.use_cases import ScheduleAppointment
from app.contexts.scheduling.domain.exceptions import (
    InvalidAppointmentReasonError,
    InvalidPatientDataError,
    InvalidTimeSlotError,
    OutsideWorkingHoursError,
    ProviderNotFoundError,
    ProviderUnavailableError,
    SlotOverlapError,
)
from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.shared.domain.exceptions import DomainError
from tests.unit.fakes import FakeUnitOfWork, FixedClock
from tests.unit.scheduling.builders import (
    NOW,
    OTHER_PROVIDER_ID,
    PROVIDER_ID,
    bogota,
    make_appointment,
    provider_snapshot,
    utc,
)
from tests.unit.scheduling.fakes import FakeProviderGateway, InMemoryAppointmentRepository

S = AppointmentStatus


def command(
    *,
    starts_at: datetime | None = None,
    ends_at: datetime | None = None,
    provider_id: UUID = PROVIDER_ID,
    patient_name: str = "  Ana   Pérez ",
    patient_email: str = " Ana.Perez@Example.com ",
    reason: str | None = "  Control anual  ",
) -> ScheduleAppointmentCommand:
    start = starts_at if starts_at is not None else bogota(7, 10)
    end = ends_at if ends_at is not None else start + timedelta(minutes=30)
    return ScheduleAppointmentCommand(
        provider_id=provider_id,
        patient_name=patient_name,
        patient_email=patient_email,
        starts_at=start,
        ends_at=end,
        reason=reason,
    )


@pytest.fixture
def use_case(
    repository: InMemoryAppointmentRepository,
    gateway: FakeProviderGateway,
    uow: FakeUnitOfWork,
    clock: FixedClock,
) -> ScheduleAppointment:
    return ScheduleAppointment(repository=repository, providers=gateway, uow=uow, clock=clock)


async def test_schedules_and_commits_once(
    use_case: ScheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
) -> None:
    appointment = await use_case.execute(command())

    assert appointment.provider_id == PROVIDER_ID
    assert appointment.status is S.SCHEDULED
    assert appointment.patient.name == "Ana Pérez"
    assert appointment.patient.email == "ana.perez@example.com"
    assert appointment.reason == "Control anual"
    assert appointment.created_at == appointment.updated_at == NOW
    # Input in -05:00 is stored in UTC.
    assert appointment.time_slot.starts_at == utc(7, 15)
    assert appointment.time_slot.ends_at == utc(7, 15, 30)
    assert appointment.time_slot.starts_at.tzinfo is UTC

    assert repository.added == [appointment.id]
    assert repository.stored(appointment.id).time_slot == appointment.time_slot
    assert uow.commits == 1
    assert uow.rollbacks == 0


async def test_uses_the_clock_for_timestamps(
    use_case: ScheduleAppointment, clock: FixedClock
) -> None:
    clock.advance(timedelta(hours=2))
    appointment = await use_case.execute(command())
    assert appointment.created_at == NOW + timedelta(hours=2)


async def test_four_hour_appointment_is_accepted(use_case: ScheduleAppointment) -> None:
    appointment = await use_case.execute(command(starts_at=bogota(7, 8), ends_at=bogota(7, 12)))
    assert appointment.time_slot.duration == timedelta(hours=4)


async def test_contiguous_appointments_do_not_conflict(
    use_case: ScheduleAppointment, uow: FakeUnitOfWork
) -> None:
    await use_case.execute(command(starts_at=bogota(7, 10), ends_at=bogota(7, 10, 30)))
    await use_case.execute(command(starts_at=bogota(7, 10, 30), ends_at=bogota(7, 11)))
    await use_case.execute(command(starts_at=bogota(7, 9, 30), ends_at=bogota(7, 10)))
    assert uow.commits == 3


@pytest.mark.parametrize("existing_status", [S.SCHEDULED, S.CONFIRMED])
@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        (bogota(7, 10), bogota(7, 10, 30)),  # exact same boundaries
        (bogota(7, 10, 15), bogota(7, 10, 45)),  # partial, later
        (bogota(7, 9, 45), bogota(7, 10, 15)),  # partial, earlier
        (bogota(7, 9, 30), bogota(7, 11)),  # contains the existing one
        (bogota(7, 10, 10), bogota(7, 10, 20)),  # inside the existing one
    ],
)
async def test_rule_7_overlap_with_an_active_appointment_is_rejected(
    use_case: ScheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    existing_status: AppointmentStatus,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    repository.seed(make_appointment(starts_at=bogota(7, 10), status=existing_status))

    with pytest.raises(SlotOverlapError) as exc_info:
        await use_case.execute(command(starts_at=starts_at, ends_at=ends_at))

    assert exc_info.value.code == "slot_overlap"
    assert len(repository) == 1
    assert repository.added == []
    assert uow.commits == 0


@pytest.mark.parametrize("existing_status", [S.COMPLETED, S.CANCELLED, S.NO_SHOW])
async def test_inactive_appointments_do_not_block_the_slot(
    use_case: ScheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    existing_status: AppointmentStatus,
) -> None:
    repository.seed(make_appointment(starts_at=bogota(7, 10), status=existing_status))
    await use_case.execute(command(starts_at=bogota(7, 10)))
    assert len(repository) == 2
    assert uow.commits == 1


async def test_appointments_of_another_provider_do_not_block_the_slot(
    use_case: ScheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
) -> None:
    repository.seed(make_appointment(provider_id=OTHER_PROVIDER_ID, starts_at=bogota(7, 10)))
    await use_case.execute(command(starts_at=bogota(7, 10)))
    assert uow.commits == 1


async def test_rule_4_unknown_provider(
    use_case: ScheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
) -> None:
    with pytest.raises(ProviderNotFoundError) as exc_info:
        await use_case.execute(command(provider_id=OTHER_PROVIDER_ID))
    assert exc_info.value.code == "not_found"
    assert str(OTHER_PROVIDER_ID) in exc_info.value.message
    assert len(repository) == 0
    assert uow.commits == 0


async def test_rule_5_inactive_provider(
    use_case: ScheduleAppointment,
    gateway: FakeProviderGateway,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
) -> None:
    gateway.register(provider_snapshot(is_active=False))
    with pytest.raises(ProviderUnavailableError) as exc_info:
        await use_case.execute(command())
    assert exc_info.value.code == "provider_unavailable"
    assert len(repository) == 0
    assert uow.commits == 0


@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        (bogota(7, 12), bogota(7, 12, 30)),  # lunch gap
        (bogota(7, 11, 45), bogota(7, 12, 15)),  # runs past the window end
        (utc(7, 8), utc(7, 8, 30)),  # "working hours" in UTC, 03:00 in Bogota
        (bogota(9, 10), bogota(9, 10, 30)),  # Wednesday: no window
    ],
)
async def test_rule_6_outside_working_hours(
    use_case: ScheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    starts_at: datetime,
    ends_at: datetime,
) -> None:
    with pytest.raises(OutsideWorkingHoursError) as exc_info:
        await use_case.execute(command(starts_at=starts_at, ends_at=ends_at))
    assert exc_info.value.code == "outside_working_hours"
    assert len(repository) == 0
    assert uow.commits == 0


async def test_rule_6_inside_local_hours_although_outside_in_utc(
    use_case: ScheduleAppointment,
) -> None:
    appointment = await use_case.execute(command(starts_at=utc(7, 22), ends_at=utc(7, 22, 30)))
    assert appointment.time_slot.starts_at == bogota(7, 17)


@pytest.mark.parametrize(
    ("starts_at", "ends_at", "fragment"),
    [
        (datetime(2030, 1, 7, 10, 0), bogota(7, 11), "zona horaria"),  # noqa: DTZ001 - rule 1
        (bogota(7, 10), bogota(7, 10), "posterior"),  # rule 2
        (bogota(7, 11), bogota(7, 10), "posterior"),  # rule 2
        (bogota(7, 8), bogota(7, 12, 1), "4 horas"),  # rule 2
        (NOW - timedelta(minutes=30), NOW, "pasado"),  # rule 3
    ],
)
async def test_rules_1_to_3_invalid_time_slot(
    use_case: ScheduleAppointment,
    gateway: FakeProviderGateway,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    starts_at: datetime,
    ends_at: datetime,
    fragment: str,
) -> None:
    with pytest.raises(InvalidTimeSlotError, match=fragment):
        await use_case.execute(command(starts_at=starts_at, ends_at=ends_at))
    assert gateway.requested == []  # rejected before asking the providers context
    assert len(repository) == 0
    assert uow.commits == 0


async def test_rule_3_start_in_the_past_after_the_clock_moves(
    use_case: ScheduleAppointment, clock: FixedClock, uow: FakeUnitOfWork
) -> None:
    clock.advance(timedelta(days=1, hours=3, minutes=1))  # Monday 15:01Z = 10:01 Bogota
    with pytest.raises(InvalidTimeSlotError, match="pasado"):
        await use_case.execute(command(starts_at=bogota(7, 10)))
    assert uow.commits == 0


@pytest.mark.parametrize(
    ("patient_name", "patient_email", "reason", "error"),
    [
        (" A ", "ana@example.com", None, InvalidPatientDataError),
        ("x" * 121, "ana@example.com", None, InvalidPatientDataError),
        ("Ana Pérez", "ana.example.com", None, InvalidPatientDataError),
        ("Ana Pérez", "ana@example.com", "x" * 501, InvalidAppointmentReasonError),
    ],
)
async def test_invalid_patient_or_reason_is_rejected_without_commit(
    use_case: ScheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    patient_name: str,
    patient_email: str,
    reason: str | None,
    error: type[DomainError],
) -> None:
    with pytest.raises(error):
        await use_case.execute(
            command(patient_name=patient_name, patient_email=patient_email, reason=reason)
        )
    assert len(repository) == 0
    assert uow.commits == 0


async def test_blank_reason_is_stored_as_none(use_case: ScheduleAppointment) -> None:
    appointment = await use_case.execute(command(reason="   "))
    assert appointment.reason is None
