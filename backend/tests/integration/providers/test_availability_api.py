"""``GET /providers/{id}/availability`` against the real database.

Busy intervals come from real ``appointments`` rows through ``SchedulingBusySlotsReader``
(the ``scheduling`` application query and its repository), so these tests also cover the
adapter between both contexts. The API clock is fixed at Monday 2030-01-07 12:00 UTC, which
is 07:00 in America/Bogota (UTC-5, no DST).
"""

from datetime import UTC, datetime, time, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.presentation.errors import VALIDATION_MESSAGE
from tests.integration.helpers import BlockRow, insert_appointment, insert_provider
from tests.unit.fakes import FixedClock

BASE = "/api/v1/providers"
MONDAY = "2030-01-07"
MONDAY_8_TO_10 = (BlockRow(0, time(8), time(10), 30),)
ALL_SLOTS = [
    {"starts_at": "2030-01-07T13:00:00Z", "ends_at": "2030-01-07T13:30:00Z"},
    {"starts_at": "2030-01-07T13:30:00Z", "ends_at": "2030-01-07T14:00:00Z"},
    {"starts_at": "2030-01-07T14:00:00Z", "ends_at": "2030-01-07T14:30:00Z"},
    {"starts_at": "2030-01-07T14:30:00Z", "ends_at": "2030-01-07T15:00:00Z"},
]


def utc(hour: int, minute: int = 0) -> datetime:
    return datetime(2030, 1, 7, hour, minute, tzinfo=UTC)


async def availability(
    api_client: AsyncClient, provider_id: UUID, on_date: str = MONDAY
) -> dict[str, Any]:
    response = await api_client.get(f"{BASE}/{provider_id}/availability", params={"date": on_date})
    assert response.status_code == 200, response.text
    body: dict[str, Any] = response.json()
    return body


async def test_offers_every_slot_of_the_day_in_utc(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)

    body = await availability(api_client, provider_id)

    assert body == {
        "provider_id": str(provider_id),
        "date": MONDAY,
        "timezone": "America/Bogota",
        "slots": ALL_SLOTS,
    }


async def test_inactive_provider_has_no_slots(api_client: AsyncClient, engine: AsyncEngine) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10, is_active=False)

    body = await availability(api_client, provider_id)

    assert body["slots"] == []
    assert body["timezone"] == "America/Bogota"


async def test_day_without_blocks_has_no_slots(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)

    body = await availability(api_client, provider_id, "2030-01-08")

    assert body == {
        "provider_id": str(provider_id),
        "date": "2030-01-08",
        "timezone": "America/Bogota",
        "slots": [],
    }


async def test_provider_without_schedule_has_no_slots(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    provider_id = await insert_provider(engine, blocks=())

    assert (await availability(api_client, provider_id))["slots"] == []


async def test_slots_that_already_started_disappear(
    api_client: AsyncClient, engine: AsyncEngine, clock: FixedClock
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)

    clock.advance(timedelta(hours=1, minutes=30))  # 13:30Z: a slot starting now is offered
    at_slot_start = await availability(api_client, provider_id)
    clock.advance(timedelta(seconds=1))
    just_after = await availability(api_client, provider_id)
    clock.advance(timedelta(hours=2))
    after_the_block = await availability(api_client, provider_id)

    assert at_slot_start["slots"] == ALL_SLOTS[1:]
    assert just_after["slots"] == ALL_SLOTS[2:]
    assert after_the_block["slots"] == []


async def test_past_dates_have_no_slots(api_client: AsyncClient, engine: AsyncEngine) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)

    assert (await availability(api_client, provider_id, "2029-12-31"))["slots"] == []


async def test_active_appointments_block_their_slots(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)
    await insert_appointment(
        engine, provider_id=provider_id, starts_at=utc(13, 30), ends_at=utc(14), status="scheduled"
    )
    await insert_appointment(
        engine,
        provider_id=provider_id,
        starts_at=utc(14, 45),
        ends_at=utc(15, 15),
        status="confirmed",
    )

    body = await availability(api_client, provider_id)

    assert body["slots"] == [ALL_SLOTS[0], ALL_SLOTS[2]]


@pytest.mark.parametrize("status", ["cancelled", "completed", "no_show"])
async def test_inactive_appointments_do_not_block(
    api_client: AsyncClient, engine: AsyncEngine, status: str
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)
    await insert_appointment(
        engine, provider_id=provider_id, starts_at=utc(13), ends_at=utc(13, 30), status=status
    )

    assert (await availability(api_client, provider_id))["slots"] == ALL_SLOTS


async def test_contiguous_and_other_providers_appointments_do_not_block(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)
    other_id = await insert_provider(engine, full_name="Otro Profesional", blocks=MONDAY_8_TO_10)
    # Ends exactly when the first slot starts / starts exactly when the last slot ends.
    await insert_appointment(
        engine, provider_id=provider_id, starts_at=utc(12, 30), ends_at=utc(13)
    )
    await insert_appointment(engine, provider_id=provider_id, starts_at=utc(15), ends_at=utc(16))
    await insert_appointment(engine, provider_id=other_id, starts_at=utc(13), ends_at=utc(15))

    assert (await availability(api_client, provider_id))["slots"] == ALL_SLOTS
    assert (await availability(api_client, other_id))["slots"] == []


async def test_appointment_covering_the_whole_block_blocks_every_slot(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)
    await insert_appointment(
        engine, provider_id=provider_id, starts_at=utc(12, 45), ends_at=utc(15, 15)
    )

    assert (await availability(api_client, provider_id))["slots"] == []


async def test_slots_follow_the_provider_time_zone(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    # Tokyo is UTC+9: Monday 2030-01-14 09:00-10:00 local is 00:00-01:00Z the same day.
    provider_id = await insert_provider(
        engine, timezone="Asia/Tokyo", blocks=(BlockRow(0, time(9), time(10), 60),)
    )

    body = await availability(api_client, provider_id, "2030-01-14")

    assert body["timezone"] == "Asia/Tokyo"
    assert body["slots"] == [
        {"starts_at": "2030-01-14T00:00:00Z", "ends_at": "2030-01-14T01:00:00Z"}
    ]


@pytest.mark.parametrize(
    "params",
    [{}, {"date": "2030-13-01"}, {"date": "07/01/2030"}, {"date": "2030-02-30"}, {"date": ""}],
)
async def test_invalid_or_missing_date_returns_422(
    api_client: AsyncClient, engine: AsyncEngine, params: dict[str, str]
) -> None:
    provider_id = await insert_provider(engine, blocks=MONDAY_8_TO_10)

    response = await api_client.get(f"{BASE}/{provider_id}/availability", params=params)

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == VALIDATION_MESSAGE
    assert [detail["field"] for detail in error["details"]] == ["date"]


async def test_unknown_provider_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.get(f"{BASE}/{uuid4()}/availability", params={"date": MONDAY})

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
