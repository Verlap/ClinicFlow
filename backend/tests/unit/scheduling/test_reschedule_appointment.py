from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.contexts.scheduling.application.commands import RescheduleAppointmentCommand
from app.contexts.scheduling.application.use_cases import RescheduleAppointment
from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.exceptions import (
    AppointmentNotFoundError,
    InvalidStatusTransitionError,
    InvalidTimeSlotError,
    OutsideWorkingHoursError,
    ProviderNotFoundError,
    ProviderUnavailableError,
    SlotOverlapError,
)
from app.contexts.scheduling.domain.value_objects import AppointmentStatus, TimeSlot
from app.shared.domain.exceptions import DomainError
from tests.unit.fakes import FakeUnitOfWork, FixedClock
from tests.unit.scheduling.builders import (
    NOW,
    OTHER_PROVIDER_ID,
    bogota,
    make_appointment,
    provider_snapshot,
    utc,
)
from tests.unit.scheduling.fakes import FakeProviderGateway, InMemoryAppointmentRepository

S = AppointmentStatus


def command(
    appointment_id: UUID, starts_at: datetime, minutes: int = 30
) -> RescheduleAppointmentCommand:
    return RescheduleAppointmentCommand(
        appointment_id=appointment_id,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(minutes=minutes),
    )


@pytest.fixture
def use_case(
    repository: InMemoryAppointmentRepository,
    gateway: FakeProviderGateway,
    uow: FakeUnitOfWork,
    clock: FixedClock,
) -> RescheduleAppointment:
    return RescheduleAppointment(repository=repository, providers=gateway, uow=uow, clock=clock)


@pytest.fixture
def existing(repository: InMemoryAppointmentRepository) -> Appointment:
    appointment = make_appointment(starts_at=bogota(7, 10))  # 10:00-10:30 Bogota
    repository.seed(appointment)
    return appointment


def assert_unchanged(
    repository: InMemoryAppointmentRepository, original: Appointment, uow: FakeUnitOfWork
) -> None:
    stored = repository.stored(original.id)
    assert stored.time_slot == original.time_slot
    assert stored.status is original.status
    assert stored.updated_at == original.updated_at
    assert repository.updated == []
    assert uow.commits == 0


@pytest.mark.parametrize("status", [S.SCHEDULED, S.CONFIRMED])
async def test_reschedules_and_commits_once(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    clock: FixedClock,
    status: AppointmentStatus,
) -> None:
    original = make_appointment(starts_at=bogota(7, 10), status=status)
    repository.seed(original)
    clock.advance(timedelta(minutes=10))

    result = await use_case.execute(command(original.id, bogota(7, 15)))

    expected = TimeSlot(starts_at=utc(7, 20), ends_at=utc(7, 20, 30))
    assert result.time_slot == expected
    assert result.status is status
    assert result.created_at == NOW
    assert result.updated_at == NOW + timedelta(minutes=10)
    stored = repository.stored(original.id)
    assert stored.time_slot == expected
    assert stored.updated_at == NOW + timedelta(minutes=10)
    assert repository.updated == [original.id]
    assert repository.locked == [original.id]
    assert uow.commits == 1


async def test_rule_7_rescheduling_excludes_the_appointment_itself(
    use_case: RescheduleAppointment, existing: Appointment, uow: FakeUnitOfWork
) -> None:
    # 10:15-10:45 overlaps the appointment's own current slot (10:00-10:30): allowed.
    result = await use_case.execute(command(existing.id, bogota(7, 10, 15)))
    assert result.time_slot.starts_at == bogota(7, 10, 15)
    assert uow.commits == 1


async def test_rescheduling_to_the_same_slot_is_allowed(
    use_case: RescheduleAppointment, existing: Appointment, uow: FakeUnitOfWork
) -> None:
    result = await use_case.execute(command(existing.id, bogota(7, 10)))
    assert result.time_slot == existing.time_slot
    assert uow.commits == 1


@pytest.mark.parametrize("other_status", [S.SCHEDULED, S.CONFIRMED])
async def test_rule_7_overlap_with_another_active_appointment(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    existing: Appointment,
    uow: FakeUnitOfWork,
    other_status: AppointmentStatus,
) -> None:
    repository.seed(make_appointment(starts_at=bogota(7, 11), status=other_status))

    with pytest.raises(SlotOverlapError):
        await use_case.execute(command(existing.id, bogota(7, 10, 45)))  # 10:45-11:15

    assert_unchanged(repository, existing, uow)


async def test_contiguous_with_another_appointment_is_allowed(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    existing: Appointment,
    uow: FakeUnitOfWork,
) -> None:
    repository.seed(make_appointment(starts_at=bogota(7, 11)))
    await use_case.execute(command(existing.id, bogota(7, 10, 30)))  # 10:30-11:00
    assert uow.commits == 1


@pytest.mark.parametrize("other_status", [S.COMPLETED, S.CANCELLED, S.NO_SHOW])
async def test_inactive_appointments_do_not_block_rescheduling(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    existing: Appointment,
    uow: FakeUnitOfWork,
    other_status: AppointmentStatus,
) -> None:
    repository.seed(make_appointment(starts_at=bogota(7, 11), status=other_status))
    await use_case.execute(command(existing.id, bogota(7, 11)))
    assert uow.commits == 1


async def test_unknown_appointment(use_case: RescheduleAppointment, uow: FakeUnitOfWork) -> None:
    missing = uuid4()
    with pytest.raises(AppointmentNotFoundError) as exc_info:
        await use_case.execute(command(missing, bogota(7, 15)))
    assert exc_info.value.code == "not_found"
    assert str(missing) in exc_info.value.message
    assert uow.commits == 0


@pytest.mark.parametrize("status", [S.COMPLETED, S.CANCELLED, S.NO_SHOW])
async def test_rule_9_terminal_appointment_cannot_be_rescheduled(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    gateway: FakeProviderGateway,
    uow: FakeUnitOfWork,
    status: AppointmentStatus,
) -> None:
    original = make_appointment(starts_at=bogota(7, 10), status=status)
    repository.seed(original)

    with pytest.raises(InvalidStatusTransitionError) as exc_info:
        await use_case.execute(command(original.id, bogota(7, 15)))

    assert exc_info.value.code == "invalid_status_transition"
    assert gateway.requested == []
    assert_unchanged(repository, original, uow)


@pytest.mark.parametrize(
    ("starts_at", "minutes", "fragment"),
    [
        (datetime(2030, 1, 7, 15, 0), 30, "zona horaria"),  # noqa: DTZ001 - rule 1
        (bogota(7, 15), 0, "posterior"),  # rule 2
        (bogota(7, 8), 241, "4 horas"),  # rule 2
        (NOW - timedelta(minutes=1), 30, "pasado"),  # rule 3
    ],
)
async def test_rules_1_to_3_invalid_new_slot(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    existing: Appointment,
    uow: FakeUnitOfWork,
    starts_at: datetime,
    minutes: int,
    fragment: str,
) -> None:
    with pytest.raises(InvalidTimeSlotError, match=fragment):
        await use_case.execute(command(existing.id, starts_at, minutes))
    assert_unchanged(repository, existing, uow)


@pytest.mark.parametrize(
    ("snapshot_available", "is_active", "error"),
    [
        (False, True, ProviderNotFoundError),  # rule 4 (provider vanished)
        (True, False, ProviderUnavailableError),  # rule 5
    ],
)
async def test_rules_4_and_5_provider_checks(
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    clock: FixedClock,
    snapshot_available: bool,
    is_active: bool,
    error: type[DomainError],
) -> None:
    gateway = FakeProviderGateway()
    if snapshot_available:
        gateway.register(provider_snapshot(is_active=is_active))
    original = make_appointment(starts_at=bogota(7, 10))
    repository.seed(original)
    use_case = RescheduleAppointment(repository=repository, providers=gateway, uow=uow, clock=clock)

    with pytest.raises(error):
        await use_case.execute(command(original.id, bogota(7, 15)))

    assert_unchanged(repository, original, uow)


@pytest.mark.parametrize(
    "starts_at",
    [
        bogota(7, 12),  # lunch gap
        utc(7, 9),  # 04:00 in Bogota
        bogota(9, 10),  # Wednesday
    ],
)
async def test_rule_6_outside_working_hours(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    existing: Appointment,
    uow: FakeUnitOfWork,
    starts_at: datetime,
) -> None:
    with pytest.raises(OutsideWorkingHoursError):
        await use_case.execute(command(existing.id, starts_at))
    assert_unchanged(repository, existing, uow)


async def test_uses_the_provider_of_the_appointment(
    use_case: RescheduleAppointment,
    repository: InMemoryAppointmentRepository,
    gateway: FakeProviderGateway,
    uow: FakeUnitOfWork,
) -> None:
    gateway.register(provider_snapshot(provider_id=OTHER_PROVIDER_ID, is_active=False))
    original = make_appointment(provider_id=OTHER_PROVIDER_ID, starts_at=bogota(7, 10))
    repository.seed(original)

    with pytest.raises(ProviderUnavailableError):
        await use_case.execute(command(original.id, bogota(7, 15)))

    assert gateway.requested == [OTHER_PROVIDER_ID]
    assert_unchanged(repository, original, uow)


class IdentityMapRepository(InMemoryAppointmentRepository):
    """Returns the live stored instance from ``get``, like an ORM identity map would."""

    def __init__(self, appointment: Appointment) -> None:
        super().__init__()
        self.live = appointment
        self.seed(appointment)

    async def get(self, appointment_id: UUID) -> Appointment | None:
        return self.live if appointment_id == self.live.id else None


async def test_failed_overlap_check_does_not_mutate_the_loaded_aggregate(
    gateway: FakeProviderGateway, uow: FakeUnitOfWork, clock: FixedClock
) -> None:
    live = make_appointment(starts_at=bogota(7, 10))
    original_slot = live.time_slot
    repository = IdentityMapRepository(live)
    repository.seed(make_appointment(starts_at=bogota(7, 11)))
    use_case = RescheduleAppointment(repository=repository, providers=gateway, uow=uow, clock=clock)

    with pytest.raises(SlotOverlapError):
        await use_case.execute(command(live.id, bogota(7, 11)))

    assert live.time_slot == original_slot
    assert live.updated_at == NOW
    assert live.pull_events() == ()
    assert uow.commits == 0
