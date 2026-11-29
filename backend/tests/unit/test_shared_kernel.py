from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.shared.application.unit_of_work import UnitOfWork
from app.shared.domain.clock import Clock, SystemClock
from app.shared.domain.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    DomainError,
    EntityNotFoundError,
)
from tests.unit.fakes import FakeUnitOfWork, FixedClock


@pytest.mark.parametrize(
    ("error_cls", "code"),
    [
        (DomainError, "domain_error"),
        (EntityNotFoundError, "not_found"),
        (BusinessRuleViolation, "business_rule_violation"),
        (ConflictError, "conflict"),
    ],
)
def test_domain_errors_expose_code_and_message(error_cls: type[DomainError], code: str) -> None:
    error = error_cls("mensaje")
    assert error.code == code
    assert error.message == "mensaje"
    assert str(error) == "mensaje"
    assert isinstance(error, DomainError)


def test_system_clock_returns_aware_utc() -> None:
    clock: Clock = SystemClock()
    assert clock.now().tzinfo is UTC


def test_fixed_clock_normalizes_to_utc_and_advances() -> None:
    bogota = timezone(timedelta(hours=-5))
    clock: Clock = FixedClock(datetime(2030, 1, 7, 9, 0, tzinfo=bogota))
    assert clock.now() == datetime(2030, 1, 7, 14, 0, tzinfo=UTC)
    assert isinstance(clock, FixedClock)
    clock.advance(timedelta(minutes=30))
    assert clock.now() == datetime(2030, 1, 7, 14, 30, tzinfo=UTC)


def test_fixed_clock_rejects_naive_datetime() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FixedClock(datetime(2030, 1, 7, 9, 0))  # noqa: DTZ001


async def test_fake_unit_of_work_counts_calls() -> None:
    uow: UnitOfWork = FakeUnitOfWork()
    await uow.commit()
    await uow.rollback()
    assert isinstance(uow, FakeUnitOfWork)
    assert (uow.commits, uow.rollbacks) == (1, 1)
