"""``/providers`` endpoints except availability, against the real database (docs/04)."""

from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncEngine

from app.shared.presentation.errors import VALIDATION_MESSAGE
from tests.integration.helpers import insert_provider

BASE = "/api/v1/providers"
MORNING = {"weekday": 0, "start_time": "08:00", "end_time": "12:00", "slot_minutes": 30}
AFTERNOON = {"weekday": 0, "start_time": "14:00", "end_time": "18:00", "slot_minutes": 30}
FRIDAY = {"weekday": 4, "start_time": "07:30", "end_time": "11:15", "slot_minutes": 45}


def valid_payload(**changes: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "full_name": "Laura Gómez",
        "specialty": "Medicina general",
        "timezone": "America/Bogota",
        "working_blocks": [MORNING, AFTERNOON],
    }
    payload.update(changes)
    return payload


def with_block(**changes: Any) -> dict[str, Any]:
    return valid_payload(working_blocks=[{**MORNING, **changes}])


def assert_validation_error(response_json: dict[str, Any], *fields: str) -> None:
    error = response_json["error"]
    assert error["code"] == "validation_error"
    assert error["message"] == VALIDATION_MESSAGE
    reported = {detail["field"] for detail in error["details"]}
    assert set(fields) <= reported, reported
    assert all(detail["message"] for detail in error["details"])


async def create_provider(api_client: AsyncClient, **changes: Any) -> dict[str, Any]:
    response = await api_client.post(BASE, json=valid_payload(**changes))
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


# --- POST /providers ----------------------------------------------------------------------


async def test_register_returns_201_with_the_contract_body(api_client: AsyncClient) -> None:
    response = await api_client.post(
        BASE,
        json=valid_payload(
            full_name="  Laura    Gómez ",
            specialty=" Medicina   general ",
            working_blocks=[FRIDAY, AFTERNOON, MORNING],
        ),
    )

    assert response.status_code == 201
    body = response.json()
    assert UUID(body["id"]).version == 4
    assert body == {
        "id": body["id"],
        "full_name": "Laura Gómez",
        "specialty": "Medicina general",
        "timezone": "America/Bogota",
        "is_active": True,
        "working_blocks": [MORNING, AFTERNOON, FRIDAY],
        "created_at": "2030-01-07T12:00:00Z",
    }


async def test_register_persists_the_provider(api_client: AsyncClient) -> None:
    created = await create_provider(api_client)

    response = await api_client.get(f"{BASE}/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


async def test_register_defaults_timezone_and_empty_schedule(api_client: AsyncClient) -> None:
    response = await api_client.post(
        BASE, json={"full_name": "Pedro Pérez", "specialty": "Pediatría"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["timezone"] == "America/Bogota"
    assert body["working_blocks"] == []


async def test_register_accepts_an_explicit_empty_schedule_and_other_zones(
    api_client: AsyncClient,
) -> None:
    body = await create_provider(api_client, timezone=" America/New_York ", working_blocks=[])

    assert body["timezone"] == "America/New_York"
    assert body["working_blocks"] == []


async def test_register_accepts_contiguous_blocks_and_the_latest_end(
    api_client: AsyncClient,
) -> None:
    blocks = [
        {"weekday": 6, "start_time": "08:00", "end_time": "12:00", "slot_minutes": 15},
        {"weekday": 6, "start_time": "12:00", "end_time": "23:59", "slot_minutes": 60},
    ]

    body = await create_provider(api_client, working_blocks=blocks)

    assert body["working_blocks"] == blocks


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        pytest.param(with_block(start_time="8:00"), "working_blocks.0.start_time", id="one-digit"),
        pytest.param(with_block(start_time="08:60"), "working_blocks.0.start_time", id="minute-60"),
        pytest.param(with_block(start_time="abc"), "working_blocks.0.start_time", id="garbage"),
        pytest.param(with_block(start_time=800), "working_blocks.0.start_time", id="number"),
        pytest.param(
            with_block(start_time="08:00:00"), "working_blocks.0.start_time", id="seconds"
        ),
        pytest.param(with_block(end_time="24:00"), "working_blocks.0.end_time", id="midnight"),
        pytest.param(with_block(end_time="07:00"), "working_blocks.0.end_time", id="start>end"),
        pytest.param(with_block(end_time="08:00"), "working_blocks.0.end_time", id="start=end"),
        pytest.param(with_block(slot_minutes=25), "working_blocks.0.slot_minutes", id="slot-25"),
        pytest.param(with_block(weekday=7), "working_blocks.0.weekday", id="weekday-7"),
        pytest.param(with_block(weekday=-1), "working_blocks.0.weekday", id="weekday-neg"),
        pytest.param(
            valid_payload(working_blocks=[MORNING, {"weekday": 1}]),
            "working_blocks.1.start_time",
            id="incomplete-block",
        ),
        pytest.param(valid_payload(timezone="Mars/Olympus"), "timezone", id="tz-unknown"),
        pytest.param(valid_payload(timezone="America"), "timezone", id="tz-directory"),
        pytest.param(valid_payload(timezone=""), "timezone", id="tz-empty"),
        pytest.param(valid_payload(timezone="../etc/passwd"), "timezone", id="tz-path"),
        pytest.param(valid_payload(timezone="A" * 65), "timezone", id="tz-too-long"),
        pytest.param(valid_payload(full_name="L"), "full_name", id="name-short"),
        pytest.param(valid_payload(full_name="  L   "), "full_name", id="name-short-trimmed"),
        pytest.param(valid_payload(full_name="L" * 121), "full_name", id="name-long"),
        pytest.param(valid_payload(full_name=None), "full_name", id="name-null"),
        pytest.param(valid_payload(specialty="M"), "specialty", id="specialty-short"),
        pytest.param(valid_payload(specialty="M" * 81), "specialty", id="specialty-long"),
        pytest.param(
            {"specialty": "Pediatría", "working_blocks": []}, "full_name", id="name-missing"
        ),
        pytest.param(valid_payload(working_blocks=None), "working_blocks", id="blocks-null"),
    ],
)
async def test_register_rejects_invalid_input_with_field_details(
    api_client: AsyncClient, payload: dict[str, Any], field: str
) -> None:
    response = await api_client.post(BASE, json=payload)

    assert response.status_code == 422
    assert_validation_error(response.json(), field)


async def test_register_reports_every_invalid_field(api_client: AsyncClient) -> None:
    response = await api_client.post(
        BASE,
        json={
            "full_name": "L",
            "specialty": "M",
            "timezone": "Nowhere/City",
            "working_blocks": [{**MORNING, "end_time": "07:00", "slot_minutes": 25}],
        },
    )

    assert response.status_code == 422
    assert_validation_error(
        response.json(),
        "full_name",
        "specialty",
        "timezone",
        "working_blocks.0.end_time",
        "working_blocks.0.slot_minutes",
    )


async def test_register_accepts_long_names_that_normalize_within_limits(
    api_client: AsyncClient,
) -> None:
    name = "Ana" + " " * 200 + "Ruiz"

    body = await create_provider(api_client, full_name=name)

    assert body["full_name"] == "Ana Ruiz"


async def test_register_rejects_overlapping_blocks_and_persists_nothing(
    api_client: AsyncClient,
) -> None:
    overlapping = {"weekday": 0, "start_time": "11:00", "end_time": "13:00", "slot_minutes": 30}

    response = await api_client.post(
        BASE, json=valid_payload(working_blocks=[MORNING, overlapping])
    )

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "overlapping_working_blocks"
    assert "08:00-12:00" in error["message"]
    assert error["details"] == []
    listing = await api_client.get(BASE, params={"active_only": "false"})
    assert listing.json()["total"] == 0


async def test_register_rejects_a_body_that_is_not_json(api_client: AsyncClient) -> None:
    response = await api_client.post(
        BASE, content=b"not json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


# --- GET /providers/{provider_id} ---------------------------------------------------------


async def test_get_unknown_provider_returns_404(api_client: AsyncClient) -> None:
    response = await api_client.get(f"{BASE}/{uuid4()}")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["details"] == []


async def test_get_reads_providers_created_outside_the_api(
    api_client: AsyncClient, engine: AsyncEngine
) -> None:
    provider_id = await insert_provider(engine, is_active=False)

    response = await api_client.get(f"{BASE}/{provider_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["is_active"] is False
    assert body["created_at"].endswith("Z")
    assert len(body["working_blocks"]) == 5


@pytest.mark.parametrize(
    ("method", "suffix", "json"),
    [
        ("GET", "", None),
        ("PUT", "/schedule", {"working_blocks": []}),
        ("PATCH", "/status", {"is_active": False}),
        ("GET", "/availability?date=2030-01-07", None),
    ],
)
async def test_malformed_provider_id_returns_422(
    api_client: AsyncClient, method: str, suffix: str, json: dict[str, Any] | None
) -> None:
    response = await api_client.request(method, f"{BASE}/not-a-uuid{suffix}", json=json)

    assert response.status_code == 422
    assert_validation_error(response.json(), "provider_id")


@pytest.mark.parametrize(
    ("method", "suffix", "json"),
    [
        ("PUT", "/schedule", {"working_blocks": [MORNING]}),
        ("PATCH", "/status", {"is_active": False}),
        ("GET", "/availability?date=2030-01-07", None),
    ],
)
async def test_unknown_provider_returns_404_on_every_endpoint(
    api_client: AsyncClient, method: str, suffix: str, json: dict[str, Any] | None
) -> None:
    response = await api_client.request(method, f"{BASE}/{uuid4()}{suffix}", json=json)

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


# --- PUT /providers/{provider_id}/schedule ------------------------------------------------


async def test_replace_schedule_returns_the_provider_with_the_new_blocks(
    api_client: AsyncClient,
) -> None:
    created = await create_provider(api_client)

    response = await api_client.put(
        f"{BASE}/{created['id']}/schedule", json={"working_blocks": [FRIDAY, MORNING]}
    )

    assert response.status_code == 200
    expected = {**created, "working_blocks": [MORNING, FRIDAY]}
    assert response.json() == expected
    stored = await api_client.get(f"{BASE}/{created['id']}")
    assert stored.json() == expected


async def test_replace_schedule_with_an_empty_list_clears_it(api_client: AsyncClient) -> None:
    created = await create_provider(api_client)

    response = await api_client.put(f"{BASE}/{created['id']}/schedule", json={"working_blocks": []})

    assert response.status_code == 200
    assert response.json()["working_blocks"] == []
    stored = await api_client.get(f"{BASE}/{created['id']}")
    assert stored.json()["working_blocks"] == []


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"working_blocks": [{**MORNING, "end_time": "07:59"}]}, "working_blocks.0.end_time"),
        ({"working_blocks": [MORNING, {**FRIDAY, "weekday": 9}]}, "working_blocks.1.weekday"),
        ({"working_blocks": [{**MORNING, "slot_minutes": 10}]}, "working_blocks.0.slot_minutes"),
        ({}, "working_blocks"),
    ],
)
async def test_replace_schedule_rejects_invalid_blocks(
    api_client: AsyncClient, payload: dict[str, Any], field: str
) -> None:
    created = await create_provider(api_client)

    response = await api_client.put(f"{BASE}/{created['id']}/schedule", json=payload)

    assert response.status_code == 422
    assert_validation_error(response.json(), field)


async def test_replace_schedule_rejects_overlaps_and_keeps_the_previous_schedule(
    api_client: AsyncClient,
) -> None:
    created = await create_provider(api_client)
    overlapping = {**AFTERNOON, "start_time": "17:00", "end_time": "19:00"}

    response = await api_client.put(
        f"{BASE}/{created['id']}/schedule", json={"working_blocks": [AFTERNOON, overlapping]}
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "overlapping_working_blocks"
    stored = await api_client.get(f"{BASE}/{created['id']}")
    assert stored.json() == created


# --- PATCH /providers/{provider_id}/status ------------------------------------------------


async def test_change_status_deactivates_and_activates_idempotently(
    api_client: AsyncClient,
) -> None:
    created = await create_provider(api_client)
    url = f"{BASE}/{created['id']}/status"

    first = await api_client.patch(url, json={"is_active": False})
    second = await api_client.patch(url, json={"is_active": False})

    assert first.status_code == second.status_code == 200
    assert first.json() == second.json() == {**created, "is_active": False}
    stored = await api_client.get(f"{BASE}/{created['id']}")
    assert stored.json()["is_active"] is False

    reactivated = await api_client.patch(url, json={"is_active": True})
    again = await api_client.patch(url, json={"is_active": True})
    assert reactivated.status_code == again.status_code == 200
    assert reactivated.json() == again.json() == created


@pytest.mark.parametrize("payload", [{}, {"is_active": "nope"}, {"is_active": None}])
async def test_change_status_rejects_invalid_bodies(
    api_client: AsyncClient, payload: dict[str, Any]
) -> None:
    created = await create_provider(api_client)

    response = await api_client.patch(f"{BASE}/{created['id']}/status", json=payload)

    assert response.status_code == 422
    assert_validation_error(response.json(), "is_active")


# --- GET /providers -----------------------------------------------------------------------


async def test_list_defaults_to_active_providers_first_page(api_client: AsyncClient) -> None:
    active = await create_provider(api_client, full_name="Ana Ruiz")
    inactive = await create_provider(api_client, full_name="Bruno Díaz")
    await api_client.patch(f"{BASE}/{inactive['id']}/status", json={"is_active": False})

    response = await api_client.get(BASE)

    assert response.status_code == 200
    assert response.json() == {"items": [active], "total": 1, "limit": 20, "offset": 0}


async def test_list_can_include_inactive_providers(api_client: AsyncClient) -> None:
    active = await create_provider(api_client, full_name="Ana Ruiz")
    inactive = await create_provider(api_client, full_name="Bruno Díaz")
    await api_client.patch(f"{BASE}/{inactive['id']}/status", json={"is_active": False})

    response = await api_client.get(BASE, params={"active_only": "false"})

    body = response.json()
    assert [item["id"] for item in body["items"]] == [active["id"], inactive["id"]]
    assert body["items"][1]["is_active"] is False
    assert body["total"] == 2


async def test_list_filters_by_specialty_ignoring_case(api_client: AsyncClient) -> None:
    general = await create_provider(api_client, full_name="Ana Ruiz", specialty="Medicina general")
    await create_provider(api_client, full_name="Carla Mejía", specialty="Pediatría")

    matching = await api_client.get(BASE, params={"specialty": "  MEDICINA   general "})
    partial = await api_client.get(BASE, params={"specialty": "Medicina"})
    blank = await api_client.get(BASE, params={"specialty": " "})

    assert matching.json()["items"] == [general]
    assert matching.json()["total"] == 1
    assert partial.json()["total"] == 0
    assert blank.json()["total"] == 2


async def test_list_orders_by_name_ignoring_case_and_paginates(api_client: AsyncClient) -> None:
    for name in ("carlos Vélez", "Beatriz Soto", "alberto Ríos"):
        await create_provider(api_client, full_name=name)

    first = await api_client.get(BASE, params={"limit": 2})
    second = await api_client.get(BASE, params={"limit": 2, "offset": 2})

    assert [item["full_name"] for item in first.json()["items"]] == [
        "alberto Ríos",
        "Beatriz Soto",
    ]
    assert first.json()["total"] == 3
    assert first.json()["limit"] == 2
    assert [item["full_name"] for item in second.json()["items"]] == ["carlos Vélez"]
    assert second.json()["offset"] == 2
    assert second.json()["total"] == 3


async def test_list_sorts_by_every_column(api_client: AsyncClient) -> None:
    rows: dict[str, dict[str, Any]] = {
        # First block of each week: Monday 14:00, Friday 07:30, none and Monday 08:00.
        "Consultorio 10": {"specialty": "Pediatría", "working_blocks": [FRIDAY, AFTERNOON]},
        "Consultorio 2": {"specialty": "Cardiología", "working_blocks": [FRIDAY]},
        "Consultorio 1": {"specialty": "Óptica", "timezone": "America/Lima", "working_blocks": []},
        "Consultorio 20": {"specialty": "Medicina general", "working_blocks": [MORNING]},
    }
    for name, changes in rows.items():
        await create_provider(api_client, full_name=name, **changes)
    everyone = (await api_client.get(BASE)).json()["items"]
    second = next(item for item in everyone if item["full_name"] == "Consultorio 2")
    await api_client.patch(f"{BASE}/{second['id']}/status", json={"is_active": False})

    async def numbers(sort_by: str, sort_dir: str) -> list[int]:
        params = {"active_only": "false", "sort_by": sort_by, "sort_dir": sort_dir}
        response = await api_client.get(BASE, params=params)
        assert response.status_code == 200, response.text
        return [int(item["full_name"].split()[1]) for item in response.json()["items"]]

    assert await numbers("full_name", "asc") == [1, 2, 10, 20]
    assert await numbers("full_name", "desc") == [20, 10, 2, 1]
    assert await numbers("specialty", "asc") == [2, 20, 1, 10]
    assert await numbers("specialty", "desc") == [10, 1, 20, 2]
    assert await numbers("timezone", "desc") == [1, 2, 10, 20]
    assert await numbers("status", "asc") == [1, 10, 20, 2]
    assert await numbers("status", "desc") == [2, 1, 10, 20]
    # Without a schedule, last in both directions.
    assert await numbers("schedule", "asc") == [20, 10, 2, 1]
    assert await numbers("schedule", "desc") == [2, 10, 20, 1]


async def test_list_accepts_the_pagination_bounds(api_client: AsyncClient) -> None:
    await create_provider(api_client)

    response = await api_client.get(BASE, params={"limit": 100, "offset": 0})
    beyond = await api_client.get(BASE, params={"limit": 1, "offset": 5})

    assert response.status_code == 200
    assert response.json()["limit"] == 100
    assert beyond.status_code == 200
    assert beyond.json() == {"items": [], "total": 1, "limit": 1, "offset": 5}


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"limit": 0}, "limit"),
        ({"limit": 101}, "limit"),
        ({"limit": "many"}, "limit"),
        ({"offset": -1}, "offset"),
        ({"active_only": "perhaps"}, "active_only"),
        ({"sort_by": "created_at"}, "sort_by"),
        ({"sort_dir": "up"}, "sort_dir"),
    ],
)
async def test_list_rejects_invalid_query_params(
    api_client: AsyncClient, params: dict[str, Any], field: str
) -> None:
    response = await api_client.get(BASE, params=params)

    assert response.status_code == 422
    assert_validation_error(response.json(), field)
