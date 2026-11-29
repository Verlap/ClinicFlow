"""FastAPI application factory and ASGI entry point (``uvicorn app.main:app``)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.shared.config import get_settings
from app.shared.presentation.health import router as health_router

DESCRIPTION = (
    "REST API for ClinicFlow: medical appointment scheduling and provider availability. "
    "All date-times are ISO 8601 with time zone; responses are always in UTC."
)

# Per docs/04-api-contract.md (section CORS): no credentials, there is no authentication.
CORS_ALLOWED_METHODS = ["GET", "POST", "PUT", "PATCH", "OPTIONS"]
CORS_ALLOWED_HEADERS = ["Content-Type"]


def create_app() -> FastAPI:
    """Build and configure the FastAPI application from the current settings."""
    settings = get_settings()

    app = FastAPI(
        title="ClinicFlow API",
        description=DESCRIPTION,
        version=__version__,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=CORS_ALLOWED_METHODS,
        allow_headers=CORS_ALLOWED_HEADERS,
        allow_credentials=False,
    )

    app.include_router(health_router, prefix=settings.API_V1_PREFIX)

    return app


app = create_app()
