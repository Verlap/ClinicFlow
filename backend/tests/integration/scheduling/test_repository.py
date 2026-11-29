"""``SqlAlchemyAppointmentRepository`` against the real schema (no commits: ``db_session``)."""

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.exceptions import SlotOverlapError
from app.contexts.scheduling.domain.value_objects import (
    AppointmentStatus,
    PatientContact,
    TimeSlot,
)
from app.contexts.scheduling.infrastructure.repositories import SqlAlchemyAppointmentRepository
from tests.integration.helpers import insert_appointment, insert_provider
from tests.integration.scheduling.conftest import bogota

CREATED_AT = datetime(2030, 1, 1, 9, 0, tzinfo=UTC)


def appointment(
    provider_id: UUID,
    starts_at: datetime,
    *,
    minutes: int = 30,
    status: AppointmentStatus = AppointmentStatus.SCHEDULED,
    reason: str | None = None,
    appointment_id: UUID | None = None,
) -> Appointment:
    return Appointment(
        id=appointment_id or uuid4(),
        provider_id=provider_id,
        patient=PatientContact(name="Ana Pérez", email="ana.perez@example.com"),
        time_slot=TimeSlot(starts_at=starts_at, ends_at=starts_at + timedelta(minutes=minutes)),
        status=status,
        reason=reason,
        created_at=CREATED_AT,
        updated_at=CREATED_AT,
    )


@pytest.fixture
def repository(db_session: AsyncSession) -> SqlAlchemyAppointmentRepository:
    return SqlAlchemyAppointmentRepository(db_session)


# --- get / add / update ---------------------------------------------------------------------


async def test_add_then_get_round_trips_every_field_in_utc(
    repository: SqlAlchemyAppointmentRepository, db_session: AsyncSession, provider_id: UUID
) -> None:
    original = appointment(
        provider_id, bogota(7, 10), status=AppointmentStatus.CONFIRMED, reason="Control"
    )
    await repository.add(original)
    db_session.expunge_all()  # force a real SELECT instead of the identity map

    loaded = await repository.get(original.id)

    assert loaded is not None
    assert loaded is not original
    assert loaded.id == original.id
    assert loaded.provider_id == provider_id
    assert loaded.patient == PatientContact(name="Ana Pérez", email="ana.perez@example.com")
    assert loaded.time_slot == original.time_slot
    assert loaded.time_slot.starts_at == datetime(2030, 1, 7, 15, 0, tzinfo=UTC)
    assert loaded.time_slot.starts_at.utcoffset() == timedelta(0)
    assert loaded.status is AppointmentStatus.CONFIRMED
    assert loaded.reason == "Control"
    assert loaded.created_at == CREATED_AT
    assert loaded.created_at.utcoffset() == timedelta(0)
    assert loaded.updated_at == CREATED_AT
    assert loaded.pull_events() == ()


async def test_get_loads_past_appointments_without_domain_rules_or_events(
    engine: AsyncEngine, repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    past = datetime(2020, 5, 4, 15, 0, tzinfo=UTC)
    appointment_id = await insert_appointment(
        engine,
        provider_id=provider_id,
        starts_at=past,
        ends_at=past + timedelta(minutes=30),
        status="completed",
    )

    loaded = await repository.get(appointment_id)

    assert loaded is not None
    assert loaded.time_slot.starts_at == past
    assert loaded.status is AppointmentStatus.COMPLETED
    assert loaded.reason is None
    assert loaded.pull_events() == ()


async def test_get_returns_none_for_unknown_id(
    repository: SqlAlchemyAppointmentRepository,
) -> None:
    assert await repository.get(uuid4()) is None


async def test_dates_are_normalized_to_utc_whatever_the_session_time_zone(
    repository: SqlAlchemyAppointmentRepository, db_session: AsyncSession, provider_id: UUID
) -> None:
    await db_session.execute(text("SET TIME ZONE 'Asia/Tokyo'"))
    original = appointment(provider_id, bogota(7, 10))
    await repository.add(original)
    db_session.expunge_all()

    loaded = await repository.get(original.id)

    assert loaded is not None
    assert loaded.time_slot.starts_at.tzinfo is UTC
    assert loaded.created_at.tzinfo is UTC
    assert loaded.updated_at.tzinfo is UTC


async def test_update_persists_status_slot_and_updated_at(
    repository: SqlAlchemyAppointmentRepository, db_session: AsyncSession, provider_id: UUID
) -> None:
    stored = appointment(provider_id, bogota(7, 10))
    await repository.add(stored)
    db_session.expunge_all()
    loaded = await repository.get(stored.id)
    assert loaded is not None
    now = datetime(2030, 1, 2, tzinfo=UTC)

    loaded.reschedule(TimeSlot(starts_at=bogota(8, 9), ends_at=bogota(8, 9, 45)), now=now)
    loaded.change_status(AppointmentStatus.CONFIRMED, now=now)
    await repository.update(loaded)
    db_session.expunge_all()

    reloaded = await repository.get(stored.id)
    assert reloaded is not None
    assert reloaded.time_slot == TimeSlot(starts_at=bogota(8, 9), ends_at=bogota(8, 9, 45))
    assert reloaded.status is AppointmentStatus.CONFIRMED
    assert reloaded.updated_at == now
    assert reloaded.created_at == CREATED_AT


async def test_update_of_an_unknown_appointment_raises_lookup_error(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    with pytest.raises(LookupError):
        await repository.update(appointment(provider_id, bogota(7, 10)))


# --- Database constraints -------------------------------------------------------------------


async def test_add_overlapping_active_appointment_raises_slot_overlap_from_the_constraint(
    repository: SqlAlchemyAppointmentRepository, db_session: AsyncSession, provider_id: UUID
) -> None:
    await repository.add(appointment(provider_id, bogota(7, 10)))

    # Bypasses the use case's pre-check: only the exclusion constraint can catch it.
    with pytest.raises(SlotOverlapError) as caught:
        await repository.add(appointment(provider_id, bogota(7, 10, 15)))

    assert isinstance(caught.value.__cause__, IntegrityError)
    db_session.expunge_all()
    rows = await db_session.execute(text("SELECT count(*) FROM appointments"))
    assert rows.scalar_one() == 1


async def test_session_stays_usable_after_an_overlap_violation(
    repository: SqlAlchemyAppointmentRepository, db_session: AsyncSession, provider_id: UUID
) -> None:
    first = appointment(provider_id, bogota(7, 10))
    await repository.add(first)
    with pytest.raises(SlotOverlapError):
        await repository.add(appointment(provider_id, bogota(7, 10)))

    contiguous = appointment(provider_id, bogota(7, 10, 30))
    await repository.add(contiguous)

    found = await repository.find_overlapping_active(
        provider_id=provider_id, starts_at=bogota(7, 0), ends_at=bogota(7, 23)
    )
    assert [item.id for item in found] == [first.id, contiguous.id]


async def test_update_into_an_occupied_slot_raises_slot_overlap(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    await repository.add(appointment(provider_id, bogota(7, 10)))
    other = appointment(provider_id, bogota(7, 11))
    await repository.add(other)

    other.time_slot = TimeSlot(starts_at=bogota(7, 10, 15), ends_at=bogota(7, 10, 45))
    with pytest.raises(SlotOverlapError):
        await repository.update(other)


async def test_overlap_with_inactive_appointments_is_accepted(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    await repository.add(
        appointment(provider_id, bogota(7, 10), status=AppointmentStatus.CANCELLED)
    )
    await repository.add(appointment(provider_id, bogota(7, 10), status=AppointmentStatus.NO_SHOW))

    await repository.add(appointment(provider_id, bogota(7, 10)))


async def test_other_integrity_errors_are_not_translated(
    repository: SqlAlchemyAppointmentRepository,
) -> None:
    # Unknown provider: foreign key violation, not an overlap.
    with pytest.raises(IntegrityError, match="fk_appointments_provider_id_providers"):
        await repository.add(appointment(uuid4(), bogota(7, 10)))


# --- find_overlapping_active ----------------------------------------------------------------


async def _seed_monday(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> dict[str, Appointment]:
    rows = {
        "ten": appointment(provider_id, bogota(7, 10)),  # 10:00-10:30
        "eleven": appointment(provider_id, bogota(7, 11), status=AppointmentStatus.CONFIRMED),
        "cancelled": appointment(provider_id, bogota(7, 10), status=AppointmentStatus.CANCELLED),
        "completed": appointment(provider_id, bogota(7, 10), status=AppointmentStatus.COMPLETED),
        "no_show": appointment(provider_id, bogota(7, 10), status=AppointmentStatus.NO_SHOW),
        "tuesday": appointment(provider_id, bogota(8, 10)),
    }
    for row in rows.values():
        await repository.add(row)
    return rows


async def _overlapping(
    repository: SqlAlchemyAppointmentRepository,
    provider_id: UUID,
    start: datetime,
    end: datetime,
    exclude_id: UUID | None = None,
) -> list[UUID]:
    found = await repository.find_overlapping_active(
        provider_id=provider_id, starts_at=start, ends_at=end, exclude_id=exclude_id
    )
    return [item.id for item in found]


async def test_find_overlapping_active_uses_half_open_intervals(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    rows = await _seed_monday(repository, provider_id)
    ten = rows["ten"].id

    assert await _overlapping(repository, provider_id, bogota(7, 10, 30), bogota(7, 11)) == []
    assert await _overlapping(repository, provider_id, bogota(7, 9, 30), bogota(7, 10)) == []
    assert await _overlapping(repository, provider_id, bogota(7, 10), bogota(7, 10, 30)) == [ten]
    assert await _overlapping(repository, provider_id, bogota(7, 10, 15), bogota(7, 10, 45)) == [
        ten
    ]
    assert await _overlapping(repository, provider_id, bogota(7, 9, 45), bogota(7, 10, 1)) == [ten]
    assert await _overlapping(repository, provider_id, bogota(7, 10, 10), bogota(7, 10, 20)) == [
        ten
    ]


async def test_find_overlapping_active_ignores_inactive_statuses_and_other_providers(
    engine: AsyncEngine, repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    rows = await _seed_monday(repository, provider_id)
    other_provider = await insert_provider(engine)
    await repository.add(appointment(other_provider, bogota(7, 10)))

    found = await _overlapping(repository, provider_id, bogota(7, 10), bogota(7, 10, 30))

    assert found == [rows["ten"].id]


async def test_find_overlapping_active_with_a_whole_day_range_is_ordered_by_start(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    rows = await _seed_monday(repository, provider_id)
    later = appointment(provider_id, bogota(7, 8))
    await repository.add(later)

    found = await _overlapping(repository, provider_id, bogota(7, 0), bogota(8, 0))

    assert found == [later.id, rows["ten"].id, rows["eleven"].id]


async def test_find_overlapping_active_can_exclude_one_appointment(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    rows = await _seed_monday(repository, provider_id)

    found = await _overlapping(
        repository, provider_id, bogota(7, 0), bogota(8, 0), exclude_id=rows["ten"].id
    )

    assert found == [rows["eleven"].id]


# --- search ---------------------------------------------------------------------------------


async def test_search_without_filters_orders_by_start_then_id_and_counts_everything(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    rows = await _seed_monday(repository, provider_id)

    items, total = await repository.search(limit=100, offset=0)

    assert total == len(rows)
    same_start = sorted(
        (rows[key].id for key in ("ten", "cancelled", "completed", "no_show")), key=str
    )
    assert [item.id for item in items] == [*same_start, rows["eleven"].id, rows["tuesday"].id]


async def test_search_paginates_with_a_total_that_ignores_limit_and_offset(
    repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    await _seed_monday(repository, provider_id)
    everything, _ = await repository.search(limit=100, offset=0)

    page, total = await repository.search(limit=2, offset=3)
    beyond, total_beyond = await repository.search(limit=2, offset=50)

    assert [item.id for item in page] == [item.id for item in everything[3:5]]
    assert total == 6
    assert beyond == []
    assert total_beyond == 6


async def test_search_filters_by_provider_status_and_start_range(
    engine: AsyncEngine, repository: SqlAlchemyAppointmentRepository, provider_id: UUID
) -> None:
    rows = await _seed_monday(repository, provider_id)
    other_provider = await insert_provider(engine)
    other = appointment(other_provider, bogota(7, 10))
    await repository.add(other)

    by_provider, provider_total = await repository.search(
        provider_id=other_provider, limit=10, offset=0
    )
    by_status, status_total = await repository.search(
        status=AppointmentStatus.CONFIRMED, limit=10, offset=0
    )
    # [from, to): 10:00 is included, the Tuesday appointment at 10:00 is excluded.
    in_range, range_total = await repository.search(
        provider_id=provider_id,
        status=AppointmentStatus.SCHEDULED,
        date_from=bogota(7, 10),
        date_to=bogota(8, 10),
        limit=10,
        offset=0,
    )
    only_from, _ = await repository.search(date_from=bogota(7, 10, 1), limit=10, offset=0)

    assert ([item.id for item in by_provider], provider_total) == ([other.id], 1)
    assert ([item.id for item in by_status], status_total) == ([rows["eleven"].id], 1)
    assert ([item.id for item in in_range], range_total) == ([rows["ten"].id], 1)
    assert [item.id for item in only_from] == [rows["eleven"].id, rows["tuesday"].id]


# --- Per-provider write lock ----------------------------------------------------------------


async def _waiting_advisory_locks(engine: AsyncEngine) -> int:
    async with engine.connect() as connection:
        result = await connection.execute(
            text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted")
        )
        return int(result.scalar_one())


async def test_concurrent_writer_waits_for_the_provider_lock_then_gets_slot_overlap(
    engine: AsyncEngine,
    session_factory: async_sessionmaker[AsyncSession],
    provider_id: UUID,
) -> None:
    async with session_factory() as first, session_factory() as second:
        await SqlAlchemyAppointmentRepository(first).add(appointment(provider_id, bogota(7, 10)))
        contender = asyncio.create_task(
            SqlAlchemyAppointmentRepository(second).add(appointment(provider_id, bogota(7, 10)))
        )
        # The condition lives in PostgreSQL (pg_locks), so it is polled for up to 5 s.
        for _ in range(250):
            if await _waiting_advisory_locks(engine):
                break
            await asyncio.sleep(0.02)
        else:
            pytest.fail("The second writer never waited for the provider lock.")
        assert not contender.done()

        await first.commit()

        with pytest.raises(SlotOverlapError):
            await contender


async def test_writes_that_do_not_block_the_agenda_skip_the_provider_lock(
    session_factory: async_sessionmaker[AsyncSession], provider_id: UUID
) -> None:
    async with session_factory() as first, session_factory() as second:
        await SqlAlchemyAppointmentRepository(first).add(appointment(provider_id, bogota(7, 10)))

        async with asyncio.timeout(5):  # would hang on the lock held by ``first``
            await SqlAlchemyAppointmentRepository(second).add(
                appointment(provider_id, bogota(7, 10), status=AppointmentStatus.CANCELLED)
            )

        await first.rollback()
        await second.rollback()


async def test_other_providers_are_not_serialized(
    engine: AsyncEngine, session_factory: async_sessionmaker[AsyncSession], provider_id: UUID
) -> None:
    other_provider = await insert_provider(engine)
    async with session_factory() as first, session_factory() as second:
        await SqlAlchemyAppointmentRepository(first).add(appointment(provider_id, bogota(7, 10)))

        async with asyncio.timeout(5):
            await SqlAlchemyAppointmentRepository(second).add(
                appointment(other_provider, bogota(7, 10))
            )

        await first.rollback()
        await second.rollback()
