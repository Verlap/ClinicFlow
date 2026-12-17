from datetime import datetime, timedelta

import pytest

from app.contexts.scheduling.application.exceptions import InvalidQueryError
from app.contexts.scheduling.application.queries import (
    DEFAULT_PAGE_LIMIT,
    MAX_PAGE_LIMIT,
    BusySlot,
    ListAppointmentsQuery,
    ListBusySlotsQuery,
)
from app.contexts.scheduling.application.use_cases import ListAppointments, ListBusySlots
from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.repositories import AppointmentSortField
from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.shared.domain.sorting import SortDirection
from tests.unit.scheduling.builders import (
    OTHER_PROVIDER_ID,
    PROVIDER_ID,
    bogota,
    make_appointment,
    utc,
)
from tests.unit.scheduling.fakes import FakeProviderGateway, InMemoryAppointmentRepository

S = AppointmentStatus


@pytest.fixture
def seeded(repository: InMemoryAppointmentRepository) -> list[Appointment]:
    """Seven appointments inserted out of order; returned sorted by start."""
    rows = [
        make_appointment(starts_at=bogota(8, 9), status=S.CONFIRMED),  # Tue 14:00Z
        make_appointment(starts_at=bogota(7, 10)),  # Mon 15:00Z
        make_appointment(starts_at=bogota(7, 8), status=S.CANCELLED),  # Mon 13:00Z
        make_appointment(starts_at=bogota(7, 14), status=S.COMPLETED),  # Mon 19:00Z
        make_appointment(provider_id=OTHER_PROVIDER_ID, starts_at=bogota(7, 9)),  # Mon 14:00Z
        make_appointment(starts_at=bogota(9, 10), status=S.NO_SHOW),  # Wed 15:00Z
        make_appointment(starts_at=bogota(7, 10, 30), status=S.CONFIRMED),  # Mon 15:30Z
    ]
    repository.seed(*rows)
    return sorted(rows, key=lambda row: row.time_slot.starts_at)


def ids(items: tuple[Appointment, ...] | list[Appointment]) -> list[object]:
    return [item.id for item in items]


# --- ListAppointments ---------------------------------------------------------------------


async def test_lists_everything_ordered_by_start_with_default_pagination(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery()
    )
    assert ids(page.items) == ids(seeded)
    assert page.total == 7
    assert (page.limit, page.offset) == (DEFAULT_PAGE_LIMIT, 0) == (20, 0)


async def test_filters_by_provider(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery(provider_id=OTHER_PROVIDER_ID)
    )
    assert [item.provider_id for item in page.items] == [OTHER_PROVIDER_ID]
    assert page.total == 1


@pytest.mark.parametrize(
    ("status", "expected"), [(S.CONFIRMED, 2), (S.SCHEDULED, 2), (S.CANCELLED, 1)]
)
async def test_filters_by_status(
    repository: InMemoryAppointmentRepository,
    seeded: list[Appointment],
    status: AppointmentStatus,
    expected: int,
) -> None:
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery(status=status)
    )
    assert {item.status for item in page.items} == {status}
    assert page.total == expected


async def test_date_range_is_half_open_on_starts_at(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    # [Mon 14:00Z, Mon 15:30Z): includes 14:00Z and 15:00Z, excludes 15:30Z.
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery(date_from=utc(7, 14), date_to=utc(7, 15, 30))
    )
    assert [item.time_slot.starts_at for item in page.items] == [utc(7, 14), utc(7, 15)]


async def test_date_filters_are_normalized_to_utc(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    # Monday 00:00-24:00 in Bogota.
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery(provider_id=PROVIDER_ID, date_from=bogota(7, 0), date_to=bogota(8, 0))
    )
    assert page.total == 4
    assert all(item.time_slot.starts_at.date() == utc(7, 0).date() for item in page.items)


async def test_open_ended_date_filters(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    use_case = ListAppointments(repository=repository, providers=FakeProviderGateway())
    since_tuesday = await use_case.execute(ListAppointmentsQuery(date_from=utc(8, 0)))
    before_tuesday = await use_case.execute(ListAppointmentsQuery(date_to=utc(8, 0)))
    assert since_tuesday.total == 2
    assert before_tuesday.total == 5


async def test_combined_filters(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery(
            provider_id=PROVIDER_ID, status=S.CONFIRMED, date_from=utc(7, 0), date_to=utc(8, 0)
        )
    )
    assert [item.time_slot.starts_at for item in page.items] == [utc(7, 15, 30)]


async def test_pagination_returns_a_window_and_the_full_total(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    use_case = ListAppointments(repository=repository, providers=FakeProviderGateway())
    first = await use_case.execute(ListAppointmentsQuery(limit=3, offset=0))
    second = await use_case.execute(ListAppointmentsQuery(limit=3, offset=3))
    last = await use_case.execute(ListAppointmentsQuery(limit=3, offset=6))
    beyond = await use_case.execute(ListAppointmentsQuery(limit=3, offset=50))

    assert ids(first.items) + ids(second.items) + ids(last.items) == ids(seeded)
    assert [len(p.items) for p in (first, second, last, beyond)] == [3, 3, 1, 0]
    assert {p.total for p in (first, second, last, beyond)} == {7}
    assert (beyond.limit, beyond.offset) == (3, 50)


async def test_empty_repository(repository: InMemoryAppointmentRepository) -> None:
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery()
    )
    assert (page.items, page.total) == ((), 0)


@pytest.mark.parametrize("limit", [1, MAX_PAGE_LIMIT])
async def test_limit_boundaries_are_accepted(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment], limit: int
) -> None:
    assert MAX_PAGE_LIMIT == 100
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery(limit=limit)
    )
    assert len(page.items) == min(limit, 7)


@pytest.mark.parametrize(
    ("limit", "offset", "fragment"),
    [
        (0, 0, "limit"),
        (-1, 0, "limit"),
        (MAX_PAGE_LIMIT + 1, 0, "limit"),
        (20, -1, "offset"),
    ],
)
async def test_invalid_pagination_is_rejected(
    repository: InMemoryAppointmentRepository, limit: int, offset: int, fragment: str
) -> None:
    with pytest.raises(InvalidQueryError, match=fragment) as exc_info:
        await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
            ListAppointmentsQuery(limit=limit, offset=offset)
        )
    assert exc_info.value.code == "validation_error"


@pytest.mark.parametrize(
    ("date_from", "date_to", "fragment"),
    [
        (datetime(2030, 1, 7), None, "zona horaria"),  # noqa: DTZ001 - naive on purpose
        (None, datetime(2030, 1, 7), "zona horaria"),  # noqa: DTZ001 - naive on purpose
        (utc(8, 0), utc(7, 0), "date_from"),
    ],
)
async def test_invalid_date_filters_are_rejected(
    repository: InMemoryAppointmentRepository,
    date_from: datetime | None,
    date_to: datetime | None,
    fragment: str,
) -> None:
    with pytest.raises(InvalidQueryError, match=fragment):
        await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
            ListAppointmentsQuery(date_from=date_from, date_to=date_to)
        )


async def test_equal_date_bounds_give_an_empty_page(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    page = await ListAppointments(repository=repository, providers=FakeProviderGateway()).execute(
        ListAppointmentsQuery(date_from=utc(7, 15), date_to=utc(7, 15))
    )
    assert page.total == 0


async def test_sorts_patients_with_numbers_by_value_in_both_directions(
    repository: InMemoryAppointmentRepository,
) -> None:
    for number in (10, 2, 20, 1, 11):
        repository.seed(make_appointment(patient_name=f"Paciente {number}"))
    use_case = ListAppointments(repository=repository, providers=FakeProviderGateway())

    async def names(direction: SortDirection) -> list[str]:
        page = await use_case.execute(
            ListAppointmentsQuery(sort_by=AppointmentSortField.PATIENT_NAME, sort_dir=direction)
        )
        return [item.patient.name for item in page.items]

    expected = [f"Paciente {number}" for number in (1, 2, 10, 11, 20)]
    assert await names(SortDirection.ASC) == expected
    assert await names(SortDirection.DESC) == expected[::-1]


async def test_sorts_by_provider_with_the_order_the_gateway_gives(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    gateway = FakeProviderGateway(ids_by_name=(OTHER_PROVIDER_ID, PROVIDER_ID))
    page = await ListAppointments(repository=repository, providers=gateway).execute(
        ListAppointmentsQuery(sort_by=AppointmentSortField.PROVIDER_NAME)
    )
    own = [row for row in seeded if row.provider_id == PROVIDER_ID]
    assert page.items[0].provider_id == OTHER_PROVIDER_ID
    assert ids(page.items)[1:] == ids(own)  # ties by start
    assert gateway.name_lookups == 1


async def test_provider_names_are_not_requested_for_other_orders(
    repository: InMemoryAppointmentRepository,
) -> None:
    gateway = FakeProviderGateway()
    use_case = ListAppointments(repository=repository, providers=gateway)
    for field in set(AppointmentSortField) - {AppointmentSortField.PROVIDER_NAME}:
        await use_case.execute(ListAppointmentsQuery(sort_by=field))
    assert gateway.name_lookups == 0


# --- ListBusySlots ------------------------------------------------------------------------


async def test_busy_slots_are_active_appointments_of_the_provider_in_range(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    # Monday in Bogota: the cancelled (08:00) and completed (14:00) ones do not block,
    # and the 09:00 one belongs to another provider.
    slots = await ListBusySlots(repository=repository).execute(
        ListBusySlotsQuery(
            provider_id=PROVIDER_ID, range_start=bogota(7, 0), range_end=bogota(8, 0)
        )
    )
    assert slots == (
        BusySlot(starts_at=utc(7, 15), ends_at=utc(7, 15, 30)),
        BusySlot(starts_at=utc(7, 15, 30), ends_at=utc(7, 16)),
    )


async def test_busy_slots_include_partial_overlaps_and_exclude_touching_ones(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    use_case = ListBusySlots(repository=repository)
    # 16:00Z is exactly when the 15:30Z appointment ends; 15:00Z is exactly when the
    # 15:00Z appointment starts. Touching boundaries are not busy.
    touching = await use_case.execute(
        ListBusySlotsQuery(provider_id=PROVIDER_ID, range_start=utc(7, 16), range_end=utc(7, 18))
    )
    before = await use_case.execute(
        ListBusySlotsQuery(provider_id=PROVIDER_ID, range_start=utc(7, 12), range_end=utc(7, 15))
    )
    partial = await use_case.execute(
        ListBusySlotsQuery(
            provider_id=PROVIDER_ID, range_start=utc(7, 15, 15), range_end=utc(7, 15, 45)
        )
    )
    assert touching == ()
    assert before == ()
    assert [slot.starts_at for slot in partial] == [utc(7, 15), utc(7, 15, 30)]


async def test_busy_slots_are_in_utc(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    slots = await ListBusySlots(repository=repository).execute(
        ListBusySlotsQuery(provider_id=PROVIDER_ID, range_start=utc(8, 0), range_end=utc(9, 0))
    )
    assert slots == (BusySlot(starts_at=utc(8, 14), ends_at=utc(8, 14, 30)),)
    assert slots[0].starts_at.utcoffset() == timedelta(0)


async def test_busy_slots_for_a_range_longer_than_an_appointment(
    repository: InMemoryAppointmentRepository, seeded: list[Appointment]
) -> None:
    slots = await ListBusySlots(repository=repository).execute(
        ListBusySlotsQuery(provider_id=PROVIDER_ID, range_start=utc(1, 0), range_end=utc(31, 0))
    )
    assert len(slots) == 3  # two Monday + one Tuesday; the Wednesday one is a no-show


@pytest.mark.parametrize(
    ("range_start", "range_end", "fragment"),
    [
        (datetime(2030, 1, 7), utc(8, 0), "zona horaria"),  # noqa: DTZ001 - naive on purpose
        (utc(7, 0), datetime(2030, 1, 8), "zona horaria"),  # noqa: DTZ001 - naive on purpose
        (utc(7, 0), utc(7, 0), "range_end"),
        (utc(8, 0), utc(7, 0), "range_end"),
    ],
)
async def test_invalid_busy_slot_range_is_rejected(
    repository: InMemoryAppointmentRepository,
    range_start: datetime,
    range_end: datetime,
    fragment: str,
) -> None:
    with pytest.raises(InvalidQueryError, match=fragment):
        await ListBusySlots(repository=repository).execute(
            ListBusySlotsQuery(
                provider_id=PROVIDER_ID, range_start=range_start, range_end=range_end
            )
        )
