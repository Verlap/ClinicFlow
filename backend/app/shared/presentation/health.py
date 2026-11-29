"""Health check endpoint (``GET {API_V1_PREFIX}/health``).

Answers without touching the database so that platform health checks and cold-start
probes stay fast. The ``?db=true`` variant from docs/04-api-contract.md arrives in Phase 3.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from app import __version__
from app.shared.config import AppEnv, Settings, get_settings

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


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description=(
        "Returns `200` with the API status, version and environment. "
        "It does not query the database, so it is safe to use as a liveness probe."
    ),
)
async def get_health(settings: Annotated[Settings, Depends(get_settings)]) -> HealthResponse:
    return HealthResponse(status="ok", version=__version__, environment=settings.APP_ENV)
