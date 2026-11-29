"""End-to-end flows that cross both contexts through their ports, using only the public API.

- ``providers`` -> ``scheduling``: availability excludes what ``scheduling`` booked
  (``BusySlotsReader``) and offers it again once cancelled.
- ``scheduling`` -> ``providers``: booking obeys the provider's current schedule and status
  (``ProviderGateway``).
"""

from typing import Any

from httpx import AsyncClient

TUESDAY = "2030-01-08"  # INTEGRATION_NOW is Monday 2030-01-07 12:00 UTC (07:00 in Bogota).


async def _create_provider(client: AsyncClient, blocks: list[dict[str, Any]]) -> str:
    response = await client.post(
        "/api/v1/providers",
        json={
            "full_name": "Laura Gómez",
            "specialty": "Medicina general",
            "timezone": "America/Bogota",
            "working_blocks": blocks,
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


async def _slots(client: AsyncClient, provider_id: str, day: str = TUESDAY) -> list[str]:
    response = await client.get(
        f"/api/v1/providers/{provider_id}/availability", params={"date": day}
    )
    assert response.status_code == 200, response.text
    return [slot["starts_at"] for slot in response.json()["slots"]]


async def _book(
    client: AsyncClient, provider_id: str, starts_at: str, ends_at: str
) -> dict[str, Any]:
    response = await client.post(
        "/api/v1/appointments",
        json={
            "provider_id": provider_id,
            "patient_name": "Ana Pérez",
            "patient_email": "ana.perez@example.com",
            "starts_at": starts_at,
            "ends_at": ends_at,
        },
    )
    body: dict[str, Any] = response.json()
    body["_status"] = response.status_code
    return body


TUESDAY_MORNING = {"weekday": 1, "start_time": "08:00", "end_time": "10:00", "slot_minutes": 30}


async def test_availability_reflects_bookings_and_cancellations(api_client: AsyncClient) -> None:
    provider_id = await _create_provider(api_client, [TUESDAY_MORNING])
    all_slots = [
        "2030-01-08T13:00:00Z",
        "2030-01-08T13:30:00Z",
        "2030-01-08T14:00:00Z",
        "2030-01-08T14:30:00Z",
    ]
    assert await _slots(api_client, provider_id) == all_slots

    booked = await _book(
        api_client, provider_id, "2030-01-08T08:30:00-05:00", "2030-01-08T09:00:00-05:00"
    )
    assert booked["_status"] == 201
    assert await _slots(api_client, provider_id) == [all_slots[0], *all_slots[2:]]

    cancel = await api_client.patch(
        f"/api/v1/appointments/{booked['id']}/status", json={"status": "cancelled"}
    )
    assert cancel.status_code == 200
    assert await _slots(api_client, provider_id) == all_slots


async def test_every_offered_slot_can_be_booked_and_then_none_is_left(
    api_client: AsyncClient,
) -> None:
    provider_id = await _create_provider(api_client, [TUESDAY_MORNING])

    for starts_at in await _slots(api_client, provider_id):
        hour, minute = int(starts_at[11:13]), int(starts_at[14:16]) + 30
        ends_at = f"{starts_at[:11]}{hour + minute // 60:02d}:{minute % 60:02d}:00Z"
        assert (await _book(api_client, provider_id, starts_at, ends_at))["_status"] == 201

    assert await _slots(api_client, provider_id) == []


async def test_booking_follows_the_current_schedule(api_client: AsyncClient) -> None:
    provider_id = await _create_provider(api_client, [TUESDAY_MORNING])

    replaced = await api_client.put(
        f"/api/v1/providers/{provider_id}/schedule",
        json={
            "working_blocks": [
                {"weekday": 1, "start_time": "14:00", "end_time": "16:00", "slot_minutes": 30}
            ]
        },
    )
    assert replaced.status_code == 200

    old_hours = await _book(api_client, provider_id, "2030-01-08T13:00:00Z", "2030-01-08T13:30:00Z")
    assert old_hours["_status"] == 422
    assert old_hours["error"]["code"] == "outside_working_hours"
    new_hours = await _book(api_client, provider_id, "2030-01-08T19:00:00Z", "2030-01-08T19:30:00Z")
    assert new_hours["_status"] == 201


async def test_deactivated_provider_cannot_be_booked_or_rescheduled(
    api_client: AsyncClient,
) -> None:
    provider_id = await _create_provider(api_client, [TUESDAY_MORNING])
    booked = await _book(api_client, provider_id, "2030-01-08T13:00:00Z", "2030-01-08T13:30:00Z")
    assert booked["_status"] == 201

    status = await api_client.patch(
        f"/api/v1/providers/{provider_id}/status", json={"is_active": False}
    )
    assert status.status_code == 200

    new = await _book(api_client, provider_id, "2030-01-08T14:00:00Z", "2030-01-08T14:30:00Z")
    assert (new["_status"], new["error"]["code"]) == (422, "provider_unavailable")
    moved = await api_client.patch(
        f"/api/v1/appointments/{booked['id']}/reschedule",
        json={"starts_at": "2030-01-08T14:00:00Z", "ends_at": "2030-01-08T14:30:00Z"},
    )
    assert (moved.status_code, moved.json()["error"]["code"]) == (422, "provider_unavailable")
    assert await _slots(api_client, provider_id) == []
    # Deactivating does not cancel existing appointments.
    existing = await api_client.get(f"/api/v1/appointments/{booked['id']}")
    assert existing.json()["status"] == "scheduled"


async def test_appointment_for_unknown_provider_is_not_found(api_client: AsyncClient) -> None:
    missing = await _book(
        api_client,
        "00000000-0000-4000-8000-000000000000",
        "2030-01-08T13:00:00Z",
        "2030-01-08T13:30:00Z",
    )

    assert (missing["_status"], missing["error"]["code"]) == (404, "not_found")
