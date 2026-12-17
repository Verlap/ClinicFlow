"""HTTP endpoints of the ``providers`` context (docs/04-api-contract.md).

Thin by design: request -> command/query -> use case -> ``to_response``. Domain errors
are not caught here; the global handlers of ``app/shared/presentation/errors.py`` turn
them into the contract's error envelope. Malformed path ids, bodies and query parameters
are rejected by FastAPI/Pydantic as ``422 validation_error``.
"""

import datetime as dt
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, status

from app.contexts.providers.application.commands import (
    ChangeProviderStatusCommand,
    RegisterProviderCommand,
    ReplaceProviderScheduleCommand,
    WorkingBlockData,
)
from app.contexts.providers.application.queries import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    MIN_LIMIT,
    GetProviderAvailabilityQuery,
    GetProviderQuery,
    ListProvidersQuery,
)
from app.contexts.providers.application.results import ProviderAvailability
from app.contexts.providers.application.use_cases import (
    ChangeProviderStatus,
    GetProvider,
    GetProviderAvailability,
    ListProviders,
    RegisterProvider,
    ReplaceProviderSchedule,
)
from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.repositories import ProviderSortField
from app.contexts.providers.infrastructure.dependencies import (
    get_change_provider_status_use_case,
    get_get_provider_use_case,
    get_list_providers_use_case,
    get_provider_availability_use_case,
    get_register_provider_use_case,
    get_replace_provider_schedule_use_case,
)
from app.contexts.providers.presentation.schemas import (
    ChangeProviderStatusRequest,
    ProviderAvailabilityResponse,
    ProviderPageResponse,
    ProviderResponse,
    RegisterProviderRequest,
    ReplaceScheduleRequest,
    TimeSlotResponse,
    WorkingBlockSchema,
)
from app.shared.domain.sorting import SortDirection
from app.shared.presentation.errors import VALIDATION_MESSAGE, error_responses

router = APIRouter(prefix="/providers", tags=["providers"])

ProviderId = Annotated[UUID, Path(description="Identificador del profesional (UUID).")]


# --- Entity -> response ---------------------------------------------------------------------


def to_response(provider: Provider) -> ProviderResponse:
    return ProviderResponse(
        id=provider.id,
        full_name=provider.full_name,
        specialty=provider.specialty.value,
        timezone=provider.timezone,
        is_active=provider.is_active,
        working_blocks=[
            WorkingBlockSchema.model_validate(block, from_attributes=True)
            for block in provider.working_blocks
        ],
        created_at=provider.created_at,
    )


def to_availability_response(availability: ProviderAvailability) -> ProviderAvailabilityResponse:
    return ProviderAvailabilityResponse(
        provider_id=availability.provider_id,
        date=availability.on_date,
        timezone=availability.timezone,
        slots=[
            TimeSlotResponse(starts_at=slot.starts_at, ends_at=slot.ends_at)
            for slot in availability.slots
        ],
    )


def _blocks(items: list[WorkingBlockSchema]) -> tuple[WorkingBlockData, ...]:
    return tuple(
        WorkingBlockData(
            weekday=item.weekday,
            start_time=item.start_time,
            end_time=item.end_time,
            slot_minutes=item.slot_minutes,
        )
        for item in items
    )


# --- OpenAPI error documentation ------------------------------------------------------------


def _error_example(summary: str, code: str, message: str, details: list[Any]) -> dict[str, Any]:
    return {
        "summary": summary,
        "value": {"error": {"code": code, "message": message, "details": details}},
    }


_NOT_FOUND = _error_example(
    "Profesional inexistente",
    "not_found",
    "No existe el profesional 8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10.",
    [],
)
_INVALID_ID = _error_example(
    "Identificador mal formado",
    "validation_error",
    VALIDATION_MESSAGE,
    [{"field": "provider_id", "message": "Input should be a valid UUID"}],
)
_INVALID_BLOCK = _error_example(
    "Datos inválidos",
    "validation_error",
    VALIDATION_MESSAGE,
    [
        {
            "field": "working_blocks.0.end_time",
            "message": "La hora de inicio del bloque debe ser anterior a la hora de fin.",
        }
    ],
)
_OVERLAPPING = _error_example(
    "Bloques solapados",
    "overlapping_working_blocks",
    "Los bloques del lunes se solapan: 08:00-12:00 y 11:00-13:00.",
    [],
)
_INVALID_QUERY = _error_example(
    "Parámetros inválidos",
    "validation_error",
    VALIDATION_MESSAGE,
    [{"field": "limit", "message": "Input should be less than or equal to 100"}],
)
_INVALID_DATE = _error_example(
    "Fecha inválida",
    "validation_error",
    VALIDATION_MESSAGE,
    [{"field": "date", "message": "Input should be a valid date in the format YYYY-MM-DD"}],
)
_INVALID_STATUS = _error_example(
    "Estado inválido",
    "validation_error",
    VALIDATION_MESSAGE,
    [{"field": "is_active", "message": "Input should be a valid boolean"}],
)


def _documented_errors(
    entries: dict[int, tuple[str, dict[str, dict[str, Any]]]],
) -> dict[int | str, dict[str, Any]]:
    """``error_responses`` plus a specific description and examples per status."""
    responses = error_responses(*entries)
    for status_code, (description, examples) in entries.items():
        responses[status_code] = {
            **responses[status_code],
            "description": description,
            "content": {"application/json": {"examples": examples}},
        }
    return responses


_NOT_FOUND_ENTRY = ("El profesional no existe (`not_found`).", {"not_found": _NOT_FOUND})


# --- Endpoints ------------------------------------------------------------------------------


@router.get(
    "",
    response_model=ProviderPageResponse,
    summary="Listar profesionales",
    description=(
        "Devuelve una página de profesionales ordenada por `sort_by` en el sentido `sort_dir` "
        "(por defecto, `full_name` ascendente) y luego por nombre e `id`, de modo que las "
        "páginas son estables. El texto se ordena sin distinguir mayúsculas y con los números "
        "por su valor (2 antes que 10). `specialty` filtra por coincidencia exacta sin "
        "distinguir mayúsculas; por defecto solo se listan profesionales activos. `total` "
        "cuenta todas las coincidencias."
    ),
    responses=_documented_errors(
        {422: ("Parámetros de consulta inválidos (`validation_error`).", {"query": _INVALID_QUERY})}
    ),
)
async def list_providers(
    use_case: Annotated[ListProviders, Depends(get_list_providers_use_case)],
    specialty: Annotated[
        str | None,
        Query(description="Especialidad exacta, sin distinguir mayúsculas ni espacios extra."),
    ] = None,
    active_only: Annotated[
        bool, Query(description="Si es `true`, solo profesionales activos.")
    ] = True,
    sort_by: Annotated[
        ProviderSortField,
        Query(
            description=(
                "Columna de orden. `schedule` compara el primer bloque de la semana (sin "
                "horario, siempre al final); `status` ascendente pone primero a los activos."
            )
        ),
    ] = ProviderSortField.FULL_NAME,
    sort_dir: Annotated[
        SortDirection, Query(description="Sentido del orden: `asc` o `desc`.")
    ] = SortDirection.ASC,
    limit: Annotated[
        int, Query(ge=MIN_LIMIT, le=MAX_LIMIT, description="Tamaño de página (1-100).")
    ] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0, description="Elementos a saltar (0 o más).")] = 0,
) -> ProviderPageResponse:
    page = await use_case.execute(
        ListProvidersQuery(
            specialty=specialty,
            active_only=active_only,
            sort_by=sort_by,
            sort_dir=sort_dir,
            limit=limit,
            offset=offset,
        )
    )
    return ProviderPageResponse(
        items=[to_response(provider) for provider in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "",
    response_model=ProviderResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Registrar un profesional",
    description=(
        "Crea un profesional activo con su horario semanal. Las horas van en `HH:MM` y se "
        "interpretan en `timezone` (IANA, por defecto `America/Bogota`). `working_blocks` "
        "puede omitirse o ir vacío. `full_name` y `specialty` se normalizan (se recortan y "
        "se colapsan los espacios) y los bloques se devuelven ordenados."
    ),
    responses=_documented_errors(
        {
            422: (
                "Datos inválidos (`validation_error`) o bloques solapados el mismo día "
                "(`overlapping_working_blocks`).",
                {"validation_error": _INVALID_BLOCK, "overlapping_working_blocks": _OVERLAPPING},
            )
        }
    ),
)
async def register_provider(
    body: RegisterProviderRequest,
    use_case: Annotated[RegisterProvider, Depends(get_register_provider_use_case)],
) -> ProviderResponse:
    provider = await use_case.execute(
        RegisterProviderCommand(
            full_name=body.full_name,
            specialty=body.specialty,
            timezone=body.timezone,
            working_blocks=_blocks(body.working_blocks),
        )
    )
    return to_response(provider)


@router.get(
    "/{provider_id}",
    response_model=ProviderResponse,
    summary="Obtener un profesional",
    description="Devuelve el profesional con su horario semanal, esté activo o no.",
    responses=_documented_errors(
        {
            404: _NOT_FOUND_ENTRY,
            422: ("Identificador mal formado (`validation_error`).", {"provider_id": _INVALID_ID}),
        }
    ),
)
async def get_provider(
    provider_id: ProviderId,
    use_case: Annotated[GetProvider, Depends(get_get_provider_use_case)],
) -> ProviderResponse:
    return to_response(await use_case.execute(GetProviderQuery(provider_id=provider_id)))


@router.put(
    "/{provider_id}/schedule",
    response_model=ProviderResponse,
    summary="Reemplazar el horario semanal",
    description=(
        "Sustituye el horario completo con las mismas reglas que el alta. Una lista vacía "
        "deja al profesional sin horario. No afecta a las citas ya agendadas. Si el nuevo "
        "horario es inválido, el anterior se conserva."
    ),
    responses=_documented_errors(
        {
            404: _NOT_FOUND_ENTRY,
            422: (
                "Datos inválidos (`validation_error`) o bloques solapados el mismo día "
                "(`overlapping_working_blocks`).",
                {
                    "validation_error": _INVALID_BLOCK,
                    "overlapping_working_blocks": _OVERLAPPING,
                    "provider_id": _INVALID_ID,
                },
            ),
        }
    ),
)
async def replace_provider_schedule(
    provider_id: ProviderId,
    body: ReplaceScheduleRequest,
    use_case: Annotated[ReplaceProviderSchedule, Depends(get_replace_provider_schedule_use_case)],
) -> ProviderResponse:
    provider = await use_case.execute(
        ReplaceProviderScheduleCommand(
            provider_id=provider_id, working_blocks=_blocks(body.working_blocks)
        )
    )
    return to_response(provider)


@router.patch(
    "/{provider_id}/status",
    response_model=ProviderResponse,
    summary="Activar o desactivar un profesional",
    description=(
        "Idempotente: enviar el estado actual responde `200` sin cambios. Desactivar no "
        "cancela las citas existentes; solo impide agendar o reprogramar nuevas "
        "(`provider_unavailable`) y deja su disponibilidad vacía."
    ),
    responses=_documented_errors(
        {
            404: _NOT_FOUND_ENTRY,
            422: (
                "Cuerpo o identificador inválido (`validation_error`).",
                {"is_active": _INVALID_STATUS, "provider_id": _INVALID_ID},
            ),
        }
    ),
)
async def change_provider_status(
    provider_id: ProviderId,
    body: ChangeProviderStatusRequest,
    use_case: Annotated[ChangeProviderStatus, Depends(get_change_provider_status_use_case)],
) -> ProviderResponse:
    provider = await use_case.execute(
        ChangeProviderStatusCommand(provider_id=provider_id, is_active=body.is_active)
    )
    return to_response(provider)


@router.get(
    "/{provider_id}/availability",
    response_model=ProviderAvailabilityResponse,
    summary="Consultar huecos disponibles",
    description=(
        "Huecos libres en UTC para una fecha local del profesional (`date`, `YYYY-MM-DD`). "
        "Excluye los huecos ocupados por citas activas (`scheduled`, `confirmed`) y los que "
        "ya empezaron; un hueco que empieza exactamente ahora todavía se ofrece. Profesional "
        "inactivo o sin bloques ese día: `slots` vacío. Solo se ofrecen huecos que "
        "`POST /appointments` aceptaría."
    ),
    responses=_documented_errors(
        {
            404: _NOT_FOUND_ENTRY,
            422: (
                "Fecha ausente o inválida, o identificador mal formado (`validation_error`).",
                {"date": _INVALID_DATE, "provider_id": _INVALID_ID},
            ),
        }
    ),
)
async def get_provider_availability(
    provider_id: ProviderId,
    on_date: Annotated[
        dt.date,
        Query(alias="date", description="Fecha local del profesional (`YYYY-MM-DD`)."),
    ],
    use_case: Annotated[GetProviderAvailability, Depends(get_provider_availability_use_case)],
) -> ProviderAvailabilityResponse:
    availability = await use_case.execute(
        GetProviderAvailabilityQuery(provider_id=provider_id, on_date=on_date)
    )
    return to_availability_response(availability)
