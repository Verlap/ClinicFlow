"""``PATCH /appointments/{id}/reschedule`` and ``PATCH /appointments/{id}/status``."""

from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.integration.helpers import insert_appointment, insert_provider
from tests.integration.scheduling.conftest import (
    APPOINTMENTS_URL,
    bogota,
    create_payload,
    detail_fields,
    error_of,
    iso_bogota,
)
from tests.unit.fakes import FixedClock


async def _create(api_client: AsyncClient, provider_id: UUID, **overrides: str) -> str:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, **overrides)
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def reschedule_url(appointment_id: object) -> str:
    return f"{APPOINTMENTS_URL}/{appointment_id}/reschedule"


def status_url(appointment_id: object) -> str:
    return f"{APPOINTMENTS_URL}/{appointment_id}/status"


def new_slot(day: int, start: tuple[int, int], end: tuple[int, int]) -> dict[str, str]:
    return {"starts_at": iso_bogota(day, *start), "ends_at": iso_bogota(day, *end)}


# --- Reschedule -----------------------------------------------------------------------------


async def test_reschedule_moves_the_appointment_and_updates_updated_at(
    api_client: AsyncClient, provider_id: UUID, clock: FixedClock
) -> None:
    appointment_id = await _create(api_client, provider_id)
    clock.advance(timedelta(minutes=5))

    response = await api_client.patch(
        reschedule_url(appointment_id), json=new_slot(8, (15, 30), (16, 0))
    )

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == appointment_id
    assert body["starts_at"] == "2030-01-08T20:30:00Z"
    assert body["ends_at"] == "2030-01-08T21:00:00Z"
    assert body["status"] == "scheduled"
    assert body["created_at"] == "2030-01-07T12:00:00Z"
    assert body["updated_at"] == "2030-01-07T12:05:00Z"
    stored = await api_client.get(f"{APPOINTMENTS_URL}/{appointment_id}")
    assert stored.json() == body


async def test_reschedule_overlapping_its_own_previous_slot_is_allowed(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    appointment_id = await _create(api_client, provider_id)  # 10:00-10:30

    response = await api_client.patch(
        reschedule_url(appointment_id), json=new_slot(7, (10, 15), (10, 45))
    )

    assert response.status_code == 200
    assert response.json()["starts_at"] == "2030-01-07T15:15:00Z"


async def test_reschedule_into_another_active_appointment_returns_409(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    appointment_id = await _create(api_client, provider_id)
    await _create(api_client, provider_id, starts_at=iso_bogota(7, 11), ends_at=iso_bogota(7, 12))

    response = await api_client.patch(
        reschedule_url(appointment_id), json=new_slot(7, (11, 30), (12, 0))
    )

    assert response.status_code == 409
    assert error_of(response.json()) == ("slot_overlap", [])
    unchanged = await api_client.get(f"{APPOINTMENTS_URL}/{appointment_id}")
    assert unchanged.json()["starts_at"] == "2030-01-07T15:00:00Z"


@pytest.mark.parametrize("status", ["completed", "cancelled", "no_show"])
async def test_reschedule_of_a_terminal_appointment_returns_422(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID, status: str
) -> None:
    appointment_id = await insert_appointment(
        engine,
        provider_id=provider_id,
        starts_at=bogota(7, 10),
        ends_at=bogota(7, 10, 30),
        status=status,
    )

    response = await api_client.patch(
        reschedule_url(appointment_id), json=new_slot(8, (10, 0), (10, 30))
    )

    assert response.status_code == 422
    assert error_of(response.json()) == ("invalid_status_transition", [])


async def test_reschedule_outside_working_hours_returns_422(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    appointment_id = await _create(api_client, provider_id)

    response = await api_client.patch(
        reschedule_url(appointment_id), json=new_slot(7, (18, 0), (18, 30))
    )

    assert response.status_code == 422
    assert error_of(response.json()) == ("outside_working_hours", [])


async def test_reschedule_into_the_past_returns_invalid_time_slot(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    appointment_id = await _create(api_client, provider_id)

    response = await api_client.patch(
        reschedule_url(appointment_id), json=new_slot(7, (6, 0), (6, 30))
    )

    assert response.status_code == 422
    assert error_of(response.json()) == ("invalid_time_slot", [])


async def test_reschedule_with_an_inactive_provider_returns_provider_unavailable(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    inactive = await insert_provider(engine, is_active=False)
    appointment_id = await insert_appointment(
        engine, provider_id=inactive, starts_at=bogota(7, 10), ends_at=bogota(7, 10, 30)
    )

    response = await api_client.patch(
        reschedule_url(appointment_id), json=new_slot(8, (10, 0), (10, 30))
    )

    assert response.status_code == 422
    assert error_of(response.json()) == ("provider_unavailable", [])


async def test_reschedule_unknown_appointment_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.patch(reschedule_url(uuid4()), json=new_slot(8, (10, 0), (10, 30)))

    assert response.status_code == 404
    assert error_of(response.json()) == ("not_found", [])


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        (
            {"starts_at": "2030-01-08T10:00:00", "ends_at": "2030-01-08T10:30:00"},
            {"starts_at", "ends_at"},
        ),
        (new_slot(8, (10, 30), (10, 0)), {"ends_at"}),
        ({}, {"starts_at", "ends_at"}),
    ],
    ids=["naive", "end-before-start", "missing"],
)
async def test_reschedule_body_validation(
    api_client: AsyncClient, body: dict[str, str], fields: set[str]
) -> None:
    response = await api_client.patch(reschedule_url(uuid4()), json=body)

    assert response.status_code == 422
    assert detail_fields(response.json()) == fields


async def test_reschedule_with_malformed_id_returns_validation_error(
    api_client: AsyncClient,
) -> None:
    response = await api_client.patch(reschedule_url("nope"), json=new_slot(8, (10, 0), (10, 30)))

    assert response.status_code == 422
    assert detail_fields(response.json()) == {"appointment_id"}


# --- Status ---------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("path", "allowed_after"),
    [
        (["confirmed"], ["completed", "cancelled", "no_show"]),
        (["cancelled"], []),
        (["no_show"], []),
        (["confirmed", "completed"], []),
        (["confirmed", "cancelled"], []),
        (["confirmed", "no_show"], []),
    ],
)
async def test_valid_status_transitions(
    api_client: AsyncClient, provider_id: UUID, path: list[str], allowed_after: list[str]
) -> None:
    appointment_id = await _create(api_client, provider_id)

    for status in path:
        response = await api_client.patch(status_url(appointment_id), json={"status": status})
        assert response.status_code == 200

    body = response.json()
    assert body["status"] == path[-1]
    assert body["allowed_transitions"] == allowed_after
    stored = await api_client.get(f"{APPOINTMENTS_URL}/{appointment_id}")
    assert stored.json()["status"] == path[-1]


@pytest.mark.parametrize(
    ("current", "requested"),
    [
        ("scheduled", "completed"),
        ("confirmed", "confirmed"),
        ("completed", "cancelled"),
        ("cancelled", "confirmed"),
        ("no_show", "completed"),
    ],
)
async def test_invalid_status_transition_returns_422(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID, current: str, requested: str
) -> None:
    appointment_id = await insert_appointment(
        engine,
        provider_id=provider_id,
        starts_at=bogota(7, 10),
        ends_at=bogota(7, 10, 30),
        status=current,
    )

    response = await api_client.patch(status_url(appointment_id), json={"status": requested})

    assert response.status_code == 422
    assert error_of(response.json()) == ("invalid_status_transition", [])


@pytest.mark.parametrize("value", ["scheduled", "pending", None])
async def test_status_outside_the_allowed_targets_is_a_validation_error(
    api_client: AsyncClient, provider_id: UUID, value: str | None
) -> None:
    appointment_id = await _create(api_client, provider_id)

    response = await api_client.patch(status_url(appointment_id), json={"status": value})

    assert response.status_code == 422
    assert detail_fields(response.json()) == {"status"}


async def test_status_of_unknown_appointment_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.patch(status_url(uuid4()), json={"status": "confirmed"})

    assert response.status_code == 404
    assert error_of(response.json()) == ("not_found", [])


async def test_cancelling_frees_the_slot_for_a_new_appointment(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    appointment_id = await _create(api_client, provider_id)
    blocked = await api_client.post(APPOINTMENTS_URL, json=create_payload(provider_id))
    assert blocked.status_code == 409

    cancelled = await api_client.patch(status_url(appointment_id), json={"status": "cancelled"})
    retried = await api_client.post(APPOINTMENTS_URL, json=create_payload(provider_id))

    assert cancelled.status_code == 200
    assert retried.status_code == 201
