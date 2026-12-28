"""FastAPI application factory and ASGI entry point (``uvicorn app.main:app``)."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.contexts.providers.presentation.router import router as providers_router
from app.contexts.scheduling.presentation.router import router as appointments_router
from app.shared.config import get_settings
from app.shared.presentation.errors import error_responses, register_exception_handlers
from app.shared.presentation.health import router as health_router
from app.shared.presentation.rate_limit import RateLimitMiddleware

DESCRIPTION = (
    "REST API for ClinicFlow: medical appointment scheduling and provider availability. "
    "All date-times are ISO 8601 with time zone; responses are always in UTC.\n\n"
    "**Public demo without authentication: do not enter real personal or medical data.** "
    "Anyone can read and change what is stored here. Requests are limited per IP address."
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
        responses=error_responses(429),
    )

    # Added before CORS so CORS wraps it: browsers can read the 429, and preflights do not count.
    app.add_middleware(
        RateLimitMiddleware,
        reads_per_minute=settings.RATE_LIMIT_READS_PER_MINUTE,
        writes_per_minute=settings.RATE_LIMIT_WRITES_PER_MINUTE,
        client_ip_header=settings.client_ip_header,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_methods=CORS_ALLOWED_METHODS,
        allow_headers=CORS_ALLOWED_HEADERS,
        allow_credentials=False,
    )

    # Domain errors become HTTP responses only through these global handlers (docs/02).
    register_exception_handlers(app)

    app.include_router(health_router, prefix=settings.API_V1_PREFIX)
    app.include_router(providers_router, prefix=settings.API_V1_PREFIX)
    app.include_router(appointments_router, prefix=settings.API_V1_PREFIX)

    return app


app = create_app()
