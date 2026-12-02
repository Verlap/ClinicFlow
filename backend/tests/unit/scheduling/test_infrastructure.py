"""Mappers and IntegrityError translation of the ``scheduling`` infrastructure (no database)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone

import pytest
from sqlalchemy.exc import EmulatedDBAPIException, IntegrityError

from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.contexts.scheduling.infrastructure.mappers import to_domain, to_orm
from app.contexts.scheduling.infrastructure.models import NO_OVERLAP_CONSTRAINT, AppointmentModel
from app.contexts.scheduling.infrastructure.repositories import violated_constraint
from tests.unit.scheduling.builders import PROVIDER_ID, bogota, make_appointment

MINUS_FIVE = timezone(timedelta(hours=-5))


def test_to_orm_then_to_domain_round_trips_every_field() -> None:
    original = make_appointment(status=AppointmentStatus.CONFIRMED, reason="Control anual")

    loaded = to_domain(to_orm(original))

    assert loaded is not original
    assert (loaded.id, loaded.provider_id, loaded.patient) == (
        original.id,
        PROVIDER_ID,
        original.patient,
    )
    assert loaded.time_slot == original.time_slot
    assert loaded.status is AppointmentStatus.CONFIRMED
    assert loaded.reason == "Control anual"
    assert (loaded.created_at, loaded.updated_at) == (original.created_at, original.updated_at)


def test_to_orm_stores_plain_values_in_utc() -> None:
    model = to_orm(make_appointment(starts_at=bogota(7, 10)))

    assert model.status == "scheduled"
    assert model.patient_name == "Ana Pérez"
    assert model.patient_email == "ana.perez@example.com"
    assert model.starts_at == datetime(2030, 1, 7, 15, 0, tzinfo=UTC)
    assert model.starts_at.tzinfo is UTC
    assert model.ends_at == datetime(2030, 1, 7, 15, 30, tzinfo=UTC)


def test_to_orm_updates_an_existing_model_in_place() -> None:
    appointment = make_appointment()
    model = to_orm(appointment)
    appointment.change_status(AppointmentStatus.CANCELLED, now=datetime(2030, 1, 7, tzinfo=UTC))

    same = to_orm(appointment, model)

    assert same is model
    assert model.status == "cancelled"
    assert model.updated_at == datetime(2030, 1, 7, tzinfo=UTC)


def test_to_domain_normalizes_offsets_to_utc_and_skips_creation_rules() -> None:
    # A past appointment with non-UTC offsets, as a driver could return it.
    model = AppointmentModel(
        id=make_appointment().id,
        provider_id=PROVIDER_ID,
        patient_name="  Ana   Pérez ",
        patient_email="ANA@EXAMPLE.COM",
        starts_at=datetime(2020, 1, 1, 10, 0, tzinfo=MINUS_FIVE),
        ends_at=datetime(2020, 1, 1, 10, 30, tzinfo=MINUS_FIVE),
        status="no_show",
        reason=None,
        created_at=datetime(2019, 12, 1, 7, 0, tzinfo=MINUS_FIVE),
        updated_at=datetime(2020, 1, 2, 7, 0, tzinfo=MINUS_FIVE),
    )

    loaded = to_domain(model)

    assert loaded.time_slot.starts_at == datetime(2020, 1, 1, 15, 0, tzinfo=UTC)
    assert loaded.time_slot.starts_at.tzinfo is UTC
    assert loaded.created_at.tzinfo is UTC
    assert loaded.updated_at == datetime(2020, 1, 2, 12, 0, tzinfo=UTC)
    assert loaded.patient.name == "Ana Pérez"
    assert loaded.patient.email == "ana@example.com"
    assert loaded.status is AppointmentStatus.NO_SHOW
    assert loaded.pull_events() == ()


# --- IntegrityError translation -------------------------------------------------------------


@dataclass
class _DriverError(Exception):
    """Stands in for an asyncpg exception, which exposes ``constraint_name`` directly."""

    constraint_name: str | None


def _integrity_error(orig: BaseException) -> IntegrityError:
    return IntegrityError("INSERT INTO appointments ...", {}, orig)


@pytest.mark.parametrize(
    ("orig", "expected"),
    [
        (_DriverError(NO_OVERLAP_CONSTRAINT), NO_OVERLAP_CONSTRAINT),
        # How SQLAlchemy's asyncpg dialect wraps the driver's exception.
        (
            EmulatedDBAPIException("exclusion violation", _DriverError(NO_OVERLAP_CONSTRAINT)),
            NO_OVERLAP_CONSTRAINT,
        ),
        (
            _DriverError("fk_appointments_provider_id_providers"),
            "fk_appointments_provider_id_providers",
        ),
        (_DriverError(None), None),
        (ValueError("no constraint"), None),
    ],
    ids=["overlap", "overlap-wrapped", "other-constraint", "no-name", "no-constraint-attribute"],
)
def test_violated_constraint_reads_the_driver_exception(
    orig: BaseException, expected: str | None
) -> None:
    assert violated_constraint(_integrity_error(orig)) == expected
