from datetime import timedelta
from itertools import product
from uuid import uuid4

import pytest

from app.contexts.scheduling.application.commands import ChangeAppointmentStatusCommand
from app.contexts.scheduling.application.queries import GetAppointmentQuery
from app.contexts.scheduling.application.use_cases import ChangeAppointmentStatus, GetAppointment
from app.contexts.scheduling.domain.exceptions import (
    AppointmentNotFoundError,
    InvalidStatusTransitionError,
)
from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from tests.unit.fakes import FakeUnitOfWork, FixedClock
from tests.unit.scheduling.builders import NOW, make_appointment
from tests.unit.scheduling.fakes import InMemoryAppointmentRepository

S = AppointmentStatus
VALID = [
    (S.SCHEDULED, S.CONFIRMED),
    (S.SCHEDULED, S.CANCELLED),
    (S.SCHEDULED, S.NO_SHOW),
    (S.CONFIRMED, S.COMPLETED),
    (S.CONFIRMED, S.CANCELLED),
    (S.CONFIRMED, S.NO_SHOW),
]
INVALID = [pair for pair in product(AppointmentStatus, AppointmentStatus) if pair not in VALID]


@pytest.fixture
def change_status(
    repository: InMemoryAppointmentRepository, uow: FakeUnitOfWork, clock: FixedClock
) -> ChangeAppointmentStatus:
    return ChangeAppointmentStatus(repository=repository, uow=uow, clock=clock)


@pytest.mark.parametrize(("current", "target"), VALID)
async def test_valid_transition_is_persisted_and_committed_once(
    change_status: ChangeAppointmentStatus,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    clock: FixedClock,
    current: AppointmentStatus,
    target: AppointmentStatus,
) -> None:
    original = make_appointment(status=current)
    repository.seed(original)
    clock.advance(timedelta(minutes=3))

    result = await change_status.execute(
        ChangeAppointmentStatusCommand(appointment_id=original.id, next_status=target)
    )

    assert result.status is target
    assert result.updated_at == NOW + timedelta(minutes=3)
    stored = repository.stored(original.id)
    assert stored.status is target
    assert stored.updated_at == NOW + timedelta(minutes=3)
    assert stored.time_slot == original.time_slot
    assert repository.locked == [original.id]
    assert repository.updated == [original.id]
    assert uow.commits == 1


@pytest.mark.parametrize(("current", "target"), INVALID)
async def test_invalid_transition_changes_nothing_and_does_not_commit(
    change_status: ChangeAppointmentStatus,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
    current: AppointmentStatus,
    target: AppointmentStatus,
) -> None:
    original = make_appointment(status=current)
    repository.seed(original)

    with pytest.raises(InvalidStatusTransitionError):
        await change_status.execute(
            ChangeAppointmentStatusCommand(appointment_id=original.id, next_status=target)
        )

    assert repository.stored(original.id).status is current
    assert repository.stored(original.id).updated_at == NOW
    assert repository.updated == []
    assert uow.commits == 0


async def test_full_lifecycle_through_the_use_case(
    change_status: ChangeAppointmentStatus,
    repository: InMemoryAppointmentRepository,
    uow: FakeUnitOfWork,
) -> None:
    original = make_appointment()
    repository.seed(original)
    for target in (S.CONFIRMED, S.COMPLETED):
        await change_status.execute(
            ChangeAppointmentStatusCommand(appointment_id=original.id, next_status=target)
        )
    assert repository.stored(original.id).status is S.COMPLETED
    assert uow.commits == 2

    with pytest.raises(InvalidStatusTransitionError):
        await change_status.execute(
            ChangeAppointmentStatusCommand(appointment_id=original.id, next_status=S.CANCELLED)
        )
    assert uow.commits == 2


async def test_change_status_of_unknown_appointment(
    change_status: ChangeAppointmentStatus, uow: FakeUnitOfWork
) -> None:
    with pytest.raises(AppointmentNotFoundError):
        await change_status.execute(
            ChangeAppointmentStatusCommand(appointment_id=uuid4(), next_status=S.CONFIRMED)
        )
    assert uow.commits == 0


async def test_get_appointment_returns_the_stored_entity(
    repository: InMemoryAppointmentRepository,
) -> None:
    original = make_appointment(reason="Control anual")
    repository.seed(original)

    result = await GetAppointment(repository=repository).execute(
        GetAppointmentQuery(appointment_id=original.id)
    )

    assert result == original
    assert result.time_slot == original.time_slot
    assert result.reason == "Control anual"


async def test_get_unknown_appointment(repository: InMemoryAppointmentRepository) -> None:
    missing = uuid4()
    with pytest.raises(AppointmentNotFoundError, match=str(missing)):
        await GetAppointment(repository=repository).execute(
            GetAppointmentQuery(appointment_id=missing)
        )
