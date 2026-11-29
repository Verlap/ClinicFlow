"""Health check endpoint (``GET {API_V1_PREFIX}/health``).

Without parameters it answers without touching the database, so platform health checks and
cold-start probes stay fast. ``?db=true`` also runs ``SELECT 1`` and answers ``503`` with
``"database": "unavailable"`` when the database does not respond (docs/04).
"""

import logging
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app import __version__
from app.shared.config import AppEnv, Settings, get_settings
from app.shared.infrastructure.db import get_session

logger = logging.getLogger("app.health")

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Liveness information about the running API instance."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"status": "ok", "version": "0.1.0", "environment": "production"}],
        },
    )

    status: Literal["ok"]
    version: str
    environment: AppEnv
    database: Literal["ok", "unavailable"] | None = None


@router.get(
    "/health",
    response_model=HealthResponse,
    response_model_exclude_none=True,
    summary="Health check",
    description=(
        "Returns `200` with the API status, version and environment. "
        "Without parameters it does not query the database, so it is safe to use as a "
        "liveness probe. With `db=true` it also runs `SELECT 1`: `database` is `ok`, or the "
        'endpoint answers `503` with `"database": "unavailable"`.'
    ),
    responses={503: {"model": HealthResponse, "description": "The database did not respond."}},
)
async def get_health(
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[AsyncSession, Depends(get_session)],
    db: Annotated[bool, Query(description="Also check the database connection.")] = False,
) -> HealthResponse | JSONResponse:
    # The session is lazy: it does not open a connection unless a statement is executed.
    response = HealthResponse(status="ok", version=__version__, environment=settings.APP_ENV)
    if not db:
        return response
    try:
        await session.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError):
        logger.warning("Health check: database unavailable", exc_info=True)
        response.database = "unavailable"
        return JSONResponse(status_code=503, content=response.model_dump(exclude_none=True))
    response.database = "ok"
    return response
