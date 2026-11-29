import pytest

from tests.unit.fakes import FakeUnitOfWork, FixedClock
from tests.unit.scheduling.builders import NOW, provider_snapshot
from tests.unit.scheduling.fakes import FakeProviderGateway, InMemoryAppointmentRepository


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(NOW)


@pytest.fixture
def repository() -> InMemoryAppointmentRepository:
    return InMemoryAppointmentRepository()


@pytest.fixture
def gateway() -> FakeProviderGateway:
    return FakeProviderGateway(provider_snapshot())


@pytest.fixture
def uow() -> FakeUnitOfWork:
    return FakeUnitOfWork()
