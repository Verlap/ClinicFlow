"""``GET /appointments/{appointment_id}`` and ``GET /appointments``."""

from datetime import timedelta
from typing import Any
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
)

HALF_HOUR = timedelta(minutes=30)

# --- GET /appointments/{appointment_id} -----------------------------------------------------


async def test_get_returns_the_created_appointment(
    api_client: AsyncClient, provider_id: UUID
) -> None:
    created = await api_client.post(APPOINTMENTS_URL, json=create_payload(provider_id))
    location = created.headers["location"]

    response = await api_client.get(location)

    assert response.status_code == 200
    assert response.json() == created.json()


@pytest.mark.parametrize(
    ("status", "allowed"),
    [
        ("scheduled", ["confirmed", "cancelled", "no_show"]),
        ("confirmed", ["completed", "cancelled", "no_show"]),
        ("completed", []),
        ("cancelled", []),
        ("no_show", []),
    ],
)
async def test_allowed_transitions_follow_the_state_machine(
    api_client: AsyncClient,
    engine: AsyncEngine,
    provider_id: UUID,
    status: str,
    allowed: list[str],
) -> None:
    appointment_id = await insert_appointment(
        engine,
        provider_id=provider_id,
        starts_at=bogota(7, 10),
        ends_at=bogota(7, 10, 30),
        status=status,
    )

    response = await api_client.get(f"{APPOINTMENTS_URL}/{appointment_id}")

    assert response.status_code == 200
    assert response.json()["status"] == status
    assert response.json()["allowed_transitions"] == allowed


async def test_past_appointments_can_be_read(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    appointment_id = await insert_appointment(
        engine,
        provider_id=provider_id,
        starts_at=bogota(1, 10),  # before the API's "now"
        ends_at=bogota(1, 10, 30),
        status="completed",
    )

    response = await api_client.get(f"{APPOINTMENTS_URL}/{appointment_id}")

    assert response.status_code == 200
    assert response.json()["starts_at"] == "2030-01-01T15:00:00Z"


async def test_get_unknown_appointment_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.get(f"{APPOINTMENTS_URL}/{uuid4()}")

    assert response.status_code == 404
    assert error_of(response.json()) == ("not_found", [])


async def test_get_with_malformed_id_returns_validation_error(api_client: AsyncClient) -> None:
    response = await api_client.get(f"{APPOINTMENTS_URL}/not-a-uuid")

    assert response.status_code == 422
    assert detail_fields(response.json()) == {"appointment_id"}


# --- GET /appointments ----------------------------------------------------------------------


async def _seed(engine: AsyncEngine, provider_id: UUID) -> dict[str, UUID]:
    """Five appointments of ``provider_id`` and one of another provider."""
    other = await insert_provider(engine, full_name="Carlos Ruiz")
    rows = {
        "tue_9": (provider_id, bogota(8, 9), "scheduled"),
        "mon_10": (provider_id, bogota(7, 10), "confirmed"),
        "mon_11": (provider_id, bogota(7, 11), "scheduled"),
        "mon_10_cancelled": (provider_id, bogota(7, 10), "cancelled"),
        "wed_8": (provider_id, bogota(9, 8), "completed"),
        "other_mon_10": (other, bogota(7, 10), "scheduled"),
    }
    ids: dict[str, UUID] = {"other_provider": other}
    for key, (owner, start, status) in rows.items():
        ids[key] = await insert_appointment(
            engine, provider_id=owner, starts_at=start, ends_at=start + HALF_HOUR, status=status
        )
    return ids


def ids_of(body: dict[str, Any]) -> list[str]:
    return [item["id"] for item in body["items"]]


async def test_list_returns_every_appointment_ordered_by_start_then_id(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    ids = await _seed(engine, provider_id)

    response = await api_client.get(APPOINTMENTS_URL)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"items", "total", "limit", "offset"}
    assert (body["total"], body["limit"], body["offset"]) == (6, 20, 0)
    ten = sorted(str(ids[key]) for key in ("mon_10", "mon_10_cancelled", "other_mon_10"))
    assert ids_of(body) == [*ten, str(ids["mon_11"]), str(ids["tue_9"]), str(ids["wed_8"])]
    assert body["items"][0]["allowed_transitions"] is not None


async def test_list_of_an_empty_table(api_client: AsyncClient) -> None:
    response = await api_client.get(APPOINTMENTS_URL)

    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0, "limit": 20, "offset": 0}


async def test_list_filters_by_provider_and_status(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    ids = await _seed(engine, provider_id)

    by_provider = await api_client.get(
        APPOINTMENTS_URL, params={"provider_id": str(ids["other_provider"])}
    )
    by_status = await api_client.get(
        APPOINTMENTS_URL, params={"provider_id": str(provider_id), "status": "scheduled"}
    )

    assert ids_of(by_provider.json()) == [str(ids["other_mon_10"])]
    assert by_provider.json()["total"] == 1
    assert ids_of(by_status.json()) == [str(ids["mon_11"]), str(ids["tue_9"])]
    assert by_status.json()["total"] == 2


async def test_list_filters_starts_at_in_a_half_open_range_with_any_offset(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    ids = await _seed(engine, provider_id)

    # [Monday 11:00 Bogota, Tuesday 09:00 Bogota): Tuesday 09:00 itself is excluded.
    response = await api_client.get(
        APPOINTMENTS_URL,
        params={"date_from": "2030-01-07T16:00:00Z", "date_to": "2030-01-08T09:00:00-05:00"},
    )

    assert response.status_code == 200
    assert ids_of(response.json()) == [str(ids["mon_11"])]
    assert response.json()["total"] == 1


async def test_list_paginates_with_limit_and_offset(
    api_client: AsyncClient, engine: AsyncEngine, provider_id: UUID
) -> None:
    await _seed(engine, provider_id)
    everything = ids_of((await api_client.get(APPOINTMENTS_URL)).json())

    page = await api_client.get(APPOINTMENTS_URL, params={"limit": 2, "offset": 2})
    beyond = await api_client.get(APPOINTMENTS_URL, params={"limit": 100, "offset": 10})

    assert page.json()["limit"] == 2
    assert page.json()["offset"] == 2
    assert page.json()["total"] == 6
    assert ids_of(page.json()) == everything[2:4]
    assert beyond.json() == {"items": [], "total": 6, "limit": 100, "offset": 10}


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"limit": 0}, "limit"),
        ({"limit": 101}, "limit"),
        ({"limit": -1}, "limit"),
        ({"offset": -1}, "offset"),
        ({"limit": "ten"}, "limit"),
        ({"status": "pending"}, "status"),
        ({"provider_id": "not-a-uuid"}, "provider_id"),
        ({"date_from": "2030-01-07T10:00:00"}, "date_from"),
        ({"date_to": "2030-01-07"}, "date_to"),
        ({"date_from": "2030-01-08T00:00:00Z", "date_to": "2030-01-07T00:00:00Z"}, "date_to"),
    ],
)
async def test_invalid_list_parameters_return_validation_error(
    api_client: AsyncClient, params: dict[str, Any], field: str
) -> None:
    response = await api_client.get(APPOINTMENTS_URL, params=params)

    assert response.status_code == 422
    assert detail_fields(response.json()) == {field}


async def test_list_limit_bounds_are_inclusive(api_client: AsyncClient) -> None:
    lowest = await api_client.get(APPOINTMENTS_URL, params={"limit": 1})
    highest = await api_client.get(APPOINTMENTS_URL, params={"limit": 100})

    assert (lowest.status_code, highest.status_code) == (200, 200)
