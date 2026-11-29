"""Global error handlers and the single error format of docs/04."""

from collections.abc import AsyncIterator

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from pydantic import BaseModel, Field, field_validator

from app.shared.domain.exceptions import (
    BusinessRuleViolation,
    ConflictError,
    DomainError,
    EntityNotFoundError,
)
from app.shared.presentation.errors import (
    INTERNAL_MESSAGE,
    VALIDATION_MESSAGE,
    error_responses,
    register_exception_handlers,
    status_for,
    validation_details,
)


class _SlotOverlapError(ConflictError):
    code = "slot_overlap"


class _OutsideHoursError(BusinessRuleViolation):
    code = "outside_working_hours"


class _Block(BaseModel):
    end_time: str = Field(min_length=5)


class _Payload(BaseModel):
    name: str = Field(min_length=2)
    blocks: list[_Block] = []

    @field_validator("name")
    @classmethod
    def _no_digits(cls, value: str) -> str:
        if any(char.isdigit() for char in value):
            raise ValueError("el nombre no puede tener dígitos")
        return value


def _build_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/raise/{kind}")
    async def _raise(kind: str) -> None:
        errors: dict[str, Exception] = {
            "not_found": EntityNotFoundError("No existe la cita."),
            "conflict": _SlotOverlapError("Choque de horario."),
            "rule": _OutsideHoursError("Fuera de horario."),
            "domain": DomainError("Error genérico."),
            "boom": RuntimeError("secreto interno"),
        }
        raise errors[kind]

    @app.post("/payload")
    async def _payload(payload: _Payload) -> _Payload:
        return payload

    @app.get("/query")
    async def _query(limit: int = 20) -> int:
        return limit

    return app


@pytest.fixture
async def http() -> AsyncIterator[AsyncClient]:
    transport = ASGITransport(app=_build_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        yield client


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (EntityNotFoundError("x"), 404),
        (ConflictError("x"), 409),
        (_SlotOverlapError("x"), 409),
        (BusinessRuleViolation("x"), 422),
        (_OutsideHoursError("x"), 422),
        (DomainError("x"), 422),
    ],
)
def test_status_for_maps_error_hierarchy(error: DomainError, status: int) -> None:
    assert status_for(error) == status


@pytest.mark.parametrize(
    ("kind", "status", "code", "message"),
    [
        ("not_found", 404, "not_found", "No existe la cita."),
        ("conflict", 409, "slot_overlap", "Choque de horario."),
        ("rule", 422, "outside_working_hours", "Fuera de horario."),
        ("domain", 422, "domain_error", "Error genérico."),
    ],
)
async def test_domain_errors_use_the_error_envelope(
    http: AsyncClient, kind: str, status: int, code: str, message: str
) -> None:
    response = await http.get(f"/raise/{kind}")

    assert response.status_code == status
    assert response.json() == {"error": {"code": code, "message": message, "details": []}}


async def test_unexpected_error_returns_internal_error_without_leaking_details(
    http: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    response = await http.get("/raise/boom")

    assert response.status_code == 500
    assert response.json() == {
        "error": {"code": "internal_error", "message": INTERNAL_MESSAGE, "details": []}
    }
    assert "secreto interno" not in response.text
    assert any(record.name == "app.errors" for record in caplog.records)


async def test_body_validation_error_lists_fields_without_body_prefix(http: AsyncClient) -> None:
    response = await http.post("/payload", json={"name": "x", "blocks": [{"end_time": "8"}]})

    assert response.status_code == 422
    body = response.json()["error"]
    assert body["code"] == "validation_error"
    assert body["message"] == VALIDATION_MESSAGE
    fields = {detail["field"]: detail["message"] for detail in body["details"]}
    assert set(fields) == {"name", "blocks.0.end_time"}
    assert fields["name"].startswith("String should have at least 2 characters")


async def test_validator_message_drops_value_error_prefix(http: AsyncClient) -> None:
    response = await http.post("/payload", json={"name": "ab1"})

    details = response.json()["error"]["details"]
    assert details == [{"field": "name", "message": "el nombre no puede tener dígitos"}]


async def test_query_validation_error_uses_parameter_name(http: AsyncClient) -> None:
    response = await http.get("/query", params={"limit": "many"})

    assert response.status_code == 422
    assert [detail["field"] for detail in response.json()["error"]["details"]] == ["limit"]


async def test_unknown_route_returns_not_found_envelope(http: AsyncClient) -> None:
    response = await http.get("/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
    assert response.json()["error"]["details"] == []


async def test_wrong_method_keeps_envelope_and_allow_header(http: AsyncClient) -> None:
    response = await http.delete("/payload")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "http_error"
    assert "POST" in response.headers["allow"]


def test_validation_details_of_errors_without_location() -> None:
    assert validation_details([{"msg": "bad", "loc": ()}]) == [
        validation_details([{"msg": "bad", "loc": ("body",)}])[0]
    ]


def test_error_responses_documents_each_status_with_error_model() -> None:
    responses = error_responses(404, 409, 422, 418)

    assert set(responses) == {404, 409, 422, 418}
    assert all(entry["model"].__name__ == "ErrorResponse" for entry in responses.values())
    assert responses[418]["description"] == "Error."
