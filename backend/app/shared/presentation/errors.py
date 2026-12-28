"""Single error format of the API and the global exception handlers.

Every 4xx/5xx response has the shape documented in ``docs/04-api-contract.md``::

    {"error": {"code": "...", "message": "...", "details": [...]}}

Domain errors are translated to HTTP only here (CLAUDE.md, rule 1). The status code is
chosen from the base class of the error; the ``code`` comes from the error itself.
"""

import logging
from collections.abc import Mapping, Sequence
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.shared.domain.exceptions import ConflictError, DomainError, EntityNotFoundError

logger = logging.getLogger("app.errors")

VALIDATION_MESSAGE = "La petición contiene datos inválidos."
INTERNAL_MESSAGE = "Ocurrió un error inesperado. Inténtalo de nuevo más tarde."

# Request locations FastAPI prefixes to every validation error path; docs/04 drops "body".
_LOCATION_PREFIXES = frozenset({"body", "query", "path", "header", "cookie"})


class ErrorDetail(BaseModel):
    field: str
    message: str


class ErrorBody(BaseModel):
    code: str
    message: str
    details: list[ErrorDetail] = []


class ErrorResponse(BaseModel):
    """Envelope of every error response."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "error": {
                        "code": "slot_overlap",
                        "message": "El profesional ya tiene una cita activa en ese horario.",
                        "details": [],
                    }
                }
            ]
        }
    )

    error: ErrorBody


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: Sequence[ErrorDetail] = (),
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    body = ErrorResponse(error=ErrorBody(code=code, message=message, details=list(details)))
    return JSONResponse(status_code=status_code, content=body.model_dump(), headers=headers)


def status_for(error: DomainError) -> int:
    """HTTP status of a domain error (docs/02, "Mapeo de errores")."""
    if isinstance(error, EntityNotFoundError):
        return 404
    if isinstance(error, ConflictError):
        return 409
    return 422


def _field_path(loc: Sequence[Any]) -> str:
    parts = list(loc)
    if parts and parts[0] in _LOCATION_PREFIXES:
        parts = parts[1:]
    return ".".join(str(part) for part in parts)


def validation_details(errors: Sequence[Any]) -> list[ErrorDetail]:
    details: list[ErrorDetail] = []
    for error in errors:
        message = str(error.get("msg", ""))
        # Errors raised inside validators come as "Value error, <our message>".
        message = message.removeprefix("Value error, ")
        details.append(ErrorDetail(field=_field_path(error.get("loc", ())), message=message))
    return details


async def _handle_domain_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, DomainError)
    return error_response(status_for(exc), exc.code, exc.message)


async def _handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)
    return error_response(
        422, "validation_error", VALIDATION_MESSAGE, validation_details(exc.errors())
    )


async def _handle_http_exception(_: Request, exc: Exception) -> JSONResponse:
    # Routing errors (unknown path -> 404, wrong method -> 405) keep the same envelope.
    assert isinstance(exc, StarletteHTTPException)
    code = "not_found" if exc.status_code == 404 else "http_error"
    message = exc.detail
    if exc.status_code == 404 and message == "Not Found":
        message = "El recurso solicitado no existe."
    return error_response(exc.status_code, code, message, headers=exc.headers)


async def _handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error on %s %s", request.method, request.url.path, exc_info=exc)
    return error_response(500, "internal_error", INTERNAL_MESSAGE)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(DomainError, _handle_domain_error)
    app.add_exception_handler(RequestValidationError, _handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, _handle_http_exception)
    app.add_exception_handler(Exception, _handle_unexpected_error)


# Reusable OpenAPI ``responses`` entries for routers.
def error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    descriptions = {
        404: "El recurso no existe (`not_found`).",
        409: "Conflicto de horario (`slot_overlap`).",
        422: "Datos inválidos o regla de negocio incumplida.",
        429: "Demasiadas peticiones desde la misma IP (`rate_limited`).",
        500: "Error inesperado (`internal_error`).",
    }
    return {
        code: {"model": ErrorResponse, "description": descriptions.get(code, "Error.")}
        for code in status_codes
    }
