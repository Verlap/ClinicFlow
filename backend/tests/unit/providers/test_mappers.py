"""Domain <-> ORM mapping of ``providers`` without a database."""

from datetime import UTC, datetime, time, timedelta, timezone
from uuid import uuid4

from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.value_objects import Specialty, WorkingBlock
from app.contexts.providers.infrastructure.mappers import apply_to_model, to_domain
from app.contexts.providers.infrastructure.models import ProviderModel, WorkingBlockModel

CREATED_AT = datetime(2030, 1, 6, 9, 30, tzinfo=UTC)
MORNING = WorkingBlock(weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30)
AFTERNOON = WorkingBlock(weekday=0, start_time=time(14), end_time=time(18), slot_minutes=20)
FRIDAY = WorkingBlock(weekday=4, start_time=time(9), end_time=time(10), slot_minutes=60)


def make_provider(*blocks: WorkingBlock) -> Provider:
    return Provider(
        full_name="Laura Gómez",
        specialty=Specialty("Medicina general"),
        timezone="America/Bogota",
        created_at=CREATED_AT,
        working_blocks=blocks,
    )


def test_new_model_round_trips_to_an_equal_provider() -> None:
    provider = make_provider(AFTERNOON, MORNING)

    model = apply_to_model(provider)

    assert model.id == provider.id
    assert model.full_name == "Laura Gómez"
    assert model.specialty == "Medicina general"
    assert model.timezone == "America/Bogota"
    assert model.is_active is True
    assert model.created_at == CREATED_AT
    assert [(row.weekday, row.start_time) for row in model.working_blocks] == [
        (0, time(8)),
        (0, time(14)),
    ]
    assert all(row.id is not None for row in model.working_blocks)
    assert to_domain(model) == provider


def test_to_domain_normalizes_datetimes_to_utc_and_sorts_blocks() -> None:
    model = ProviderModel(
        id=uuid4(),
        full_name="Ana Ruiz",
        specialty="Pediatría",
        timezone="America/Bogota",
        is_active=False,
        created_at=datetime(2030, 1, 6, 4, 30, tzinfo=timezone(timedelta(hours=-5))),
        working_blocks=[
            WorkingBlockModel(
                id=uuid4(), weekday=4, start_time=time(9), end_time=time(10), slot_minutes=60
            ),
            WorkingBlockModel(
                id=uuid4(), weekday=0, start_time=time(8), end_time=time(12), slot_minutes=30
            ),
        ],
    )

    provider = to_domain(model)

    assert provider.created_at == CREATED_AT
    assert provider.created_at.tzinfo is UTC
    assert provider.is_active is False
    assert provider.working_blocks == (MORNING, FRIDAY)


def test_applying_to_an_existing_model_keeps_unchanged_rows_and_replaces_the_rest() -> None:
    provider = make_provider(MORNING, AFTERNOON)
    model = apply_to_model(provider)
    morning_row, afternoon_row = model.working_blocks

    provider.replace_schedule([FRIDAY, MORNING])
    provider.deactivate()
    same_model = apply_to_model(provider, model)

    assert same_model is model
    assert model.is_active is False
    assert model.working_blocks[0] is morning_row
    assert afternoon_row not in model.working_blocks
    assert [(row.weekday, row.start_time) for row in model.working_blocks] == [
        (0, time(8)),
        (4, time(9)),
    ]
    assert to_domain(model) == provider


def test_applying_an_unchanged_schedule_keeps_every_row() -> None:
    provider = make_provider(MORNING, AFTERNOON)
    model = apply_to_model(provider)
    rows = list(model.working_blocks)

    apply_to_model(provider, model)

    assert model.working_blocks == rows


def test_applying_an_empty_schedule_removes_every_row() -> None:
    provider = make_provider(MORNING)
    model = apply_to_model(provider)

    provider.replace_schedule([])
    apply_to_model(provider, model)

    assert model.working_blocks == []
