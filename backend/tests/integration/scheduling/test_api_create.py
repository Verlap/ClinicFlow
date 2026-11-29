"""``POST /appointments`` end to end (router, use case, gateway to ``providers``, database)."""

from datetime import UTC, datetime, time
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from tests.integration.helpers import BlockRow, insert_appointment, insert_provider
from tests.integration.scheduling.conftest import (
    APPOINTMENTS_URL,
    bogota,
    count_appointments,
    create_payload,
    detail_fields,
    error_of,
    iso_bogota,
)

APPOINTMENT_KEYS = {
    "id",
    "provider_id",
    "patient_name",
    "patient_email",
    "starts_at",
    "ends_at",
    "status",
    "reason",
    "allowed_transitions",
    "created_at",
    "updated_at",
}


# --- Success --------------------------------------------------------------------------------


async def test_create_returns_201_with_the_appointment_and_its_location(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL,
        json=create_payload(provider_id, patient_email="Ana.Perez@Example.com"),
    )

    assert response.status_code == 201
    body = response.json()
    assert set(body) == APPOINTMENT_KEYS
    appointment_id = UUID(body["id"])
    assert response.headers["location"] == f"/api/v1/appointments/{appointment_id}"
    assert body == {
        "id": str(appointment_id),
        "provider_id": str(provider_id),
        "patient_name": "Ana Pérez",
        "patient_email": "ana.perez@example.com",
        # Sent as 10:00-05:00, answered in UTC with "Z".
        "starts_at": "2030-01-07T15:00:00Z",
        "ends_at": "2030-01-07T15:30:00Z",
        "status": "scheduled",
        "reason": "Control anual",
        "allowed_transitions": ["confirmed", "cancelled", "no_show"],
        "created_at": "2030-01-07T12:00:00Z",
        "updated_at": "2030-01-07T12:00:00Z",
    }
    async with engine.connect() as connection:
        row = (
            await connection.execute(
                text("SELECT starts_at, ends_at, status FROM appointments WHERE id = :id"),
                {"id": appointment_id},
            )
        ).one()
    assert row.starts_at == datetime(2030, 1, 7, 15, 0, tzinfo=UTC)
    assert row.ends_at == datetime(2030, 1, 7, 15, 30, tzinfo=UTC)
    assert row.status == "scheduled"


async def test_create_without_reason_stores_null(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    payload = create_payload(provider_id)
    del payload["reason"]

    response = await api_client.post(APPOINTMENTS_URL, json=payload)

    assert response.status_code == 201
    assert response.json()["reason"] is None


async def test_contiguous_slots_are_accepted(api_client: AsyncClient, provider_id: UUID) -> None:
    first = await api_client.post(APPOINTMENTS_URL, json=create_payload(provider_id))
    second = await api_client.post(
        APPOINTMENTS_URL,
        json=create_payload(
            provider_id, starts_at=iso_bogota(7, 10, 30), ends_at=iso_bogota(7, 11)
        ),
    )

    assert (first.status_code, second.status_code) == (201, 201)


async def test_slot_at_the_edges_of_the_working_day_is_accepted(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL,
        json=create_payload(provider_id, starts_at=iso_bogota(7, 16), ends_at=iso_bogota(7, 17)),
    )

    assert response.status_code == 201


# --- Business errors ------------------------------------------------------------------------


async def test_unknown_provider_returns_404(api_client: AsyncClient, engine: AsyncEngine) -> None:
    response = await api_client.post(APPOINTMENTS_URL, json=create_payload(uuid4()))

    assert response.status_code == 404
    assert error_of(response.json()) == ("not_found", [])
    assert await count_appointments(engine) == 0


async def test_inactive_provider_returns_422_provider_unavailable(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    inactive = await insert_provider(engine, is_active=False)

    response = await api_client.post(APPOINTMENTS_URL, json=create_payload(inactive))

    assert response.status_code == 422
    assert error_of(response.json()) == ("provider_unavailable", [])


@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        pytest.param(iso_bogota(7, 17), iso_bogota(7, 17, 30), id="after-closing"),
        pytest.param(iso_bogota(7, 16, 45), iso_bogota(7, 17, 15), id="crosses-closing"),
        pytest.param(iso_bogota(7, 7, 30), iso_bogota(7, 8, 30), id="before-opening"),
        pytest.param(iso_bogota(12, 10), iso_bogota(12, 10, 30), id="saturday"),
    ],
)
async def test_slot_outside_working_hours_returns_422(
    api_client: AsyncClient, provider_id: UUID, starts_at: str, ends_at: str
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, starts_at=starts_at, ends_at=ends_at)
    )

    assert response.status_code == 422
    assert error_of(response.json()) == ("outside_working_hours", [])


async def test_working_hours_are_evaluated_in_the_provider_time_zone(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    # Madrid, Mondays 09:00-10:00 local = 08:00-09:00 UTC (CET, UTC+1 in January). The API
    # "now" is Monday 2030-01-07 12:00 UTC, so the next Monday is used.
    madrid = await insert_provider(
        engine, timezone="Europe/Madrid", blocks=[BlockRow(0, time(9), time(10))]
    )
    inside = create_payload(
        madrid, starts_at="2030-01-14T08:00:00Z", ends_at="2030-01-14T09:00:00Z"
    )
    outside = create_payload(
        madrid, starts_at="2030-01-14T09:00:00Z", ends_at="2030-01-14T09:30:00Z"
    )

    accepted = await api_client.post(APPOINTMENTS_URL, json=inside)
    rejected = await api_client.post(APPOINTMENTS_URL, json=outside)

    assert accepted.status_code == 201
    assert rejected.status_code == 422
    assert error_of(rejected.json())[0] == "outside_working_hours"


@pytest.mark.parametrize(
    ("starts_at", "ends_at"),
    [
        pytest.param(iso_bogota(7, 6), iso_bogota(7, 6, 30), id="in-the-past"),
        pytest.param(iso_bogota(7, 8), iso_bogota(7, 12, 30), id="longer-than-4h"),
    ],
)
async def test_invalid_time_slot_returns_422(
    api_client: AsyncClient, provider_id: UUID, starts_at: str, ends_at: str
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, starts_at=starts_at, ends_at=ends_at)
    )

    assert response.status_code == 422
    assert error_of(response.json()) == ("invalid_time_slot", [])


async def test_slot_that_started_one_second_ago_is_in_the_past(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL,
        json=create_payload(
            provider_id, starts_at="2030-01-07T11:59:59Z", ends_at="2030-01-07T12:29:59Z"
        ),
    )

    assert response.status_code == 422
    assert error_of(response.json())[0] == "invalid_time_slot"


async def test_overlapping_active_appointment_returns_409(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    await insert_appointment(
        engine, provider_id=provider_id, starts_at=bogota(7, 10, 15), ends_at=bogota(7, 10, 45)
    )

    response = await api_client.post(APPOINTMENTS_URL, json=create_payload(provider_id))

    assert response.status_code == 409
    assert error_of(response.json()) == ("slot_overlap", [])
    assert await count_appointments(engine) == 1


async def test_patient_name_blank_after_normalization_returns_invalid_patient_data(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, patient_name="  a   ")
    )

    assert response.status_code == 422
    assert error_of(response.json()) == ("invalid_patient_data", [])


# --- Request validation (Pydantic) ----------------------------------------------------------


async def test_naive_datetimes_return_validation_error(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL,
        json=create_payload(
            provider_id, starts_at="2030-01-07T10:00:00", ends_at="2030-01-07T10:30:00"
        ),
    )

    assert response.status_code == 422
    assert detail_fields(response.json()) == {"starts_at", "ends_at"}


async def test_invalid_email_returns_validation_error(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, patient_email="no-es-un-correo")
    )

    assert response.status_code == 422
    assert detail_fields(response.json()) == {"patient_email"}


@pytest.mark.parametrize(
    "ends_at",
    [pytest.param(iso_bogota(7, 10), id="equal"), pytest.param(iso_bogota(7, 9), id="before")],
)
async def test_end_not_after_start_returns_validation_error_on_ends_at(
    api_client: AsyncClient, provider_id: UUID, ends_at: str
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, ends_at=ends_at)
    )

    assert response.status_code == 422
    _, details = error_of(response.json())
    assert details == [{"field": "ends_at", "message": "ends_at debe ser posterior a starts_at"}]


async def test_missing_fields_are_listed_in_details(api_client: AsyncClient) -> None:
    response = await api_client.post(APPOINTMENTS_URL, json={"reason": "x"})

    assert response.status_code == 422
    assert detail_fields(response.json()) == {
        "provider_id",
        "patient_name",
        "patient_email",
        "starts_at",
        "ends_at",
    }


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("reason", "x" * 501, id="reason-too-long"),
        pytest.param("patient_name", "A", id="name-too-short"),
        pytest.param("patient_name", "A" * 121, id="name-too-long"),
        pytest.param("patient_email", f"{'a' * 170}@example.com", id="email-too-long"),
        pytest.param("provider_id", "not-a-uuid", id="bad-provider-id"),
    ],
)
async def test_field_constraints_return_validation_error(
    api_client: AsyncClient, provider_id: UUID, field: str, value: str
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, **{field: value})
    )

    assert response.status_code == 422
    assert detail_fields(response.json()) == {field}


async def test_reason_of_exactly_500_characters_is_accepted(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    response = await api_client.post(
        APPOINTMENTS_URL, json=create_payload(provider_id, reason="x" * 500)
    )

    assert response.status_code == 201
