"""OpenAPI documentation of the ``providers`` endpoints (what ``/docs`` shows)."""

from typing import Any

import pytest
from fastapi import FastAPI

PREFIX = "/api/v1/providers"
ENDPOINTS = [
    ("get", PREFIX, "200", {"422"}),
    ("post", PREFIX, "201", {"422"}),
    ("get", f"{PREFIX}/{{provider_id}}", "200", {"404", "422"}),
    ("put", f"{PREFIX}/{{provider_id}}/schedule", "200", {"404", "422"}),
    ("patch", f"{PREFIX}/{{provider_id}}/status", "200", {"404", "422"}),
    ("get", f"{PREFIX}/{{provider_id}}/availability", "200", {"404", "422"}),
]


@pytest.fixture
def openapi(app: FastAPI) -> dict[str, Any]:
    return app.openapi()


@pytest.mark.parametrize(("method", "path", "success", "errors"), ENDPOINTS)
def test_every_endpoint_is_documented_with_its_errors(
    openapi: dict[str, Any], method: str, path: str, success: str, errors: set[str]
) -> None:
    operation = openapi["paths"][path][method]

    assert operation["summary"]
    assert operation["description"]
    assert operation["tags"] == ["providers"]
    assert set(operation["responses"]) == {success, "429"} | errors
    for status in errors:
        response = operation["responses"][status]
        content = response["content"]["application/json"]
        assert content["schema"] == {"$ref": "#/components/schemas/ErrorResponse"}
        assert content["examples"], f"{method} {path} {status} has no error examples"
        assert response["description"]


def test_error_examples_use_the_contract_codes(openapi: dict[str, Any]) -> None:
    operation = openapi["paths"][PREFIX]["post"]
    examples = operation["responses"]["422"]["content"]["application/json"]["examples"]

    codes = {example["value"]["error"]["code"] for example in examples.values()}

    assert codes == {"validation_error", "overlapping_working_blocks"}


@pytest.mark.parametrize(
    "schema",
    [
        "WorkingBlockSchema",
        "RegisterProviderRequest",
        "ReplaceScheduleRequest",
        "ChangeProviderStatusRequest",
        "ProviderResponse",
        "ProviderPageResponse",
        "TimeSlotResponse",
        "ProviderAvailabilityResponse",
    ],
)
def test_schemas_include_examples(openapi: dict[str, Any], schema: str) -> None:
    assert openapi["components"]["schemas"][schema]["examples"]


def test_times_are_documented_as_hh_mm_strings(openapi: dict[str, Any]) -> None:
    properties = openapi["components"]["schemas"]["WorkingBlockSchema"]["properties"]

    for name in ("start_time", "end_time"):
        assert properties[name]["type"] == "string"
        assert properties[name]["pattern"]
    assert properties["slot_minutes"]["enum"] == [15, 20, 30, 45, 60]


def test_query_parameters_are_documented_with_their_bounds(openapi: dict[str, Any]) -> None:
    parameters = {
        parameter["name"]: parameter for parameter in openapi["paths"][PREFIX]["get"]["parameters"]
    }
    availability = openapi["paths"][f"{PREFIX}/{{provider_id}}/availability"]["get"]
    date_parameter = next(item for item in availability["parameters"] if item["name"] == "date")

    assert set(parameters) == {
        "specialty",
        "active_only",
        "sort_by",
        "sort_dir",
        "limit",
        "offset",
    }
    assert parameters["limit"]["schema"]["minimum"] == 1
    assert parameters["limit"]["schema"]["maximum"] == 100
    assert parameters["limit"]["schema"]["default"] == 20
    assert parameters["offset"]["schema"]["minimum"] == 0
    assert parameters["active_only"]["schema"]["default"] is True
    assert all(parameter["description"] for parameter in parameters.values())
    assert date_parameter["required"] is True
    assert date_parameter["schema"]["format"] == "date"
