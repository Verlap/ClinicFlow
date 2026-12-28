"""Schemas and OpenAPI documentation of the ``appointments`` endpoints (no database)."""

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.contexts.scheduling.presentation.schemas import (
    AppointmentCreate,
    AppointmentListParams,
    AppointmentStatusUpdate,
    to_response,
)
from tests.unit.scheduling.builders import PROVIDER_ID, bogota, make_appointment

OPERATIONS: dict[tuple[str, str], set[str]] = {
    ("/api/v1/appointments", "get"): {"200", "422"},
    ("/api/v1/appointments", "post"): {"201", "404", "409", "422"},
    ("/api/v1/appointments/{appointment_id}", "get"): {"200", "404", "422"},
    ("/api/v1/appointments/{appointment_id}/reschedule", "patch"): {"200", "404", "409", "422"},
    ("/api/v1/appointments/{appointment_id}/status", "patch"): {"200", "404", "422"},
}


# --- Schemas --------------------------------------------------------------------------------


def test_create_schema_examples_are_valid_requests() -> None:
    examples = AppointmentCreate.model_json_schema()["examples"]

    assert examples
    for example in examples:
        AppointmentCreate.model_validate(example)


def test_create_schema_reports_ends_at_not_after_starts_at_on_the_ends_at_field() -> None:
    with pytest.raises(ValidationError) as caught:
        AppointmentCreate.model_validate(
            {
                "provider_id": str(PROVIDER_ID),
                "patient_name": "Ana Pérez",
                "patient_email": "ana@example.com",
                "starts_at": "2030-01-07T10:00:00-05:00",
                "ends_at": "2030-01-07T15:00:00Z",  # same instant
            }
        )

    errors = caught.value.errors()
    assert [(error["loc"], error["msg"]) for error in errors] == [
        (("ends_at",), "Value error, ends_at debe ser posterior a starts_at")
    ]


def test_status_update_accepts_only_target_statuses() -> None:
    for status in ("confirmed", "completed", "cancelled", "no_show"):
        body = AppointmentStatusUpdate.model_validate({"status": status})
        assert body.target_status() is AppointmentStatus(status)
    with pytest.raises(ValidationError):
        AppointmentStatusUpdate.model_validate({"status": "scheduled"})


def test_list_params_reject_date_to_before_date_from_but_accept_equal() -> None:
    moment = datetime(2030, 1, 7, tzinfo=UTC)

    assert AppointmentListParams(date_from=moment, date_to=moment).date_to == moment
    with pytest.raises(ValidationError, match="date_to"):
        AppointmentListParams(date_from=moment, date_to=moment.replace(day=6))


def test_to_response_renders_the_entity_in_utc_with_allowed_transitions() -> None:
    appointment = make_appointment(starts_at=bogota(7, 10), reason="Control")

    body = to_response(appointment).model_dump(mode="json")

    assert body["starts_at"] == "2030-01-07T15:00:00Z"
    assert body["created_at"] == "2030-01-06T12:00:00Z"
    assert body["allowed_transitions"] == ["confirmed", "cancelled", "no_show"]
    assert body["status"] == "scheduled"
    assert body["reason"] == "Control"


# --- OpenAPI --------------------------------------------------------------------------------


@pytest.fixture
async def openapi(client: AsyncClient) -> dict[str, Any]:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    document: dict[str, Any] = response.json()
    return document


@pytest.mark.parametrize(("path", "method"), list(OPERATIONS))
def test_every_operation_is_documented(openapi: dict[str, Any], path: str, method: str) -> None:
    operation = openapi["paths"][path][method]

    assert operation["summary"]
    assert len(operation["description"]) > 40
    assert operation["tags"] == ["appointments"]
    assert set(operation["responses"]) == OPERATIONS[(path, method)] | {"429"}
    for code, response in operation["responses"].items():
        assert response["description"]
        if code.startswith("4"):
            schema = response["content"]["application/json"]["schema"]
            assert schema == {"$ref": "#/components/schemas/ErrorResponse"}


def test_create_documents_the_location_header(openapi: dict[str, Any]) -> None:
    created = openapi["paths"]["/api/v1/appointments"]["post"]["responses"]["201"]

    assert "Location" in created["headers"]


@pytest.mark.parametrize(
    "schema",
    [
        "AppointmentCreate",
        "AppointmentReschedule",
        "AppointmentStatusUpdate",
        "AppointmentResponse",
        "AppointmentListResponse",
    ],
)
def test_schemas_have_examples(openapi: dict[str, Any], schema: str) -> None:
    assert openapi["components"]["schemas"][schema]["examples"]


def test_path_and_query_parameters_are_described(openapi: dict[str, Any]) -> None:
    listing = openapi["paths"]["/api/v1/appointments"]["get"]["parameters"]
    detail = openapi["paths"]["/api/v1/appointments/{appointment_id}"]["get"]["parameters"]

    names = {parameter["name"] for parameter in listing}
    assert names == {
        "provider_id",
        "status",
        "date_from",
        "date_to",
        "sort_by",
        "sort_dir",
        "limit",
        "offset",
    }
    for parameter in [*listing, *detail]:
        assert parameter.get("description"), parameter["name"]
    assert detail[0]["schema"]["format"] == "uuid"
