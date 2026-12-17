"""HTTP endpoints of the ``scheduling`` context (docs/04-api-contract.md).

Thin by design: request -> command/query, use case, entity -> response. Domain errors are not
caught here; the global handlers turn them into the contract's error envelope.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query, Response, status

from app.contexts.scheduling.application.commands import (
    ChangeAppointmentStatusCommand,
    RescheduleAppointmentCommand,
    ScheduleAppointmentCommand,
)
from app.contexts.scheduling.application.queries import (
    GetAppointmentQuery,
    ListAppointmentsQuery,
)
from app.contexts.scheduling.application.use_cases import (
    ChangeAppointmentStatus,
    GetAppointment,
    ListAppointments,
    RescheduleAppointment,
    ScheduleAppointment,
)
from app.contexts.scheduling.infrastructure.dependencies import (
    get_change_appointment_status_use_case,
    get_get_appointment_use_case,
    get_list_appointments_use_case,
    get_reschedule_appointment_use_case,
    get_schedule_appointment_use_case,
)
from app.contexts.scheduling.presentation.schemas import (
    AppointmentCreate,
    AppointmentListParams,
    AppointmentListResponse,
    AppointmentReschedule,
    AppointmentResponse,
    AppointmentStatusUpdate,
    to_response,
)
from app.shared.config import Settings, get_settings
from app.shared.presentation.errors import error_responses

router = APIRouter(prefix="/appointments", tags=["appointments"])

AppointmentId = Annotated[UUID, Path(description="Identificador (UUID) de la cita.")]


@router.get(
    "",
    response_model=AppointmentListResponse,
    summary="Listar citas",
    description=(
        "Devuelve una página de citas ordenadas por `sort_by` en el sentido `sort_dir` (por "
        "defecto, `starts_at` ascendente; desempate por `starts_at` e `id`). Los nombres se "
        "ordenan sin distinguir mayúsculas y con los números por su valor (2 antes que 10). "
        "Filtros opcionales: `provider_id`, `status` y el rango `[date_from, date_to)` "
        "sobre `starts_at` (fechas con zona horaria). `total` cuenta todas las citas que "
        "cumplen los filtros, sin importar `limit` y `offset`. Parámetros inválidos (por "
        "ejemplo `limit` fuera de 1-100 o fechas sin zona horaria) responden `422 "
        "validation_error`."
    ),
    responses=error_responses(422),
)
async def list_appointments(
    params: Annotated[AppointmentListParams, Query()],
    use_case: Annotated[ListAppointments, Depends(get_list_appointments_use_case)],
) -> AppointmentListResponse:
    page = await use_case.execute(
        ListAppointmentsQuery(
            provider_id=params.provider_id,
            status=params.status,
            date_from=params.date_from,
            date_to=params.date_to,
            sort_by=params.sort_by,
            sort_dir=params.sort_dir,
            limit=params.limit,
            offset=params.offset,
        )
    )
    return AppointmentListResponse(
        items=[to_response(item) for item in page.items],
        total=page.total,
        limit=page.limit,
        offset=page.offset,
    )


@router.post(
    "",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Agendar una cita",
    description=(
        "Crea una cita en estado `scheduled`. Las fechas deben incluir zona horaria y la "
        "respuesta las devuelve en UTC. Reglas: el inicio no puede estar en el pasado y la "
        "cita dura como máximo 4 horas (`invalid_time_slot`); el profesional debe existir "
        "(`404`) y estar activo (`provider_unavailable`); el horario debe caer completo en un "
        "bloque de su jornada, en su zona horaria (`outside_working_hours`); y no puede "
        "solaparse con otra cita activa del profesional (`409 slot_overlap`, garantizado "
        "también ante peticiones concurrentes por una restricción de la base de datos). La "
        "cabecera `Location` apunta a la cita creada."
    ),
    responses={
        status.HTTP_201_CREATED: {
            "description": "Cita creada.",
            "headers": {
                "Location": {
                    "description": "Ruta de la cita creada: `/api/v1/appointments/{id}`.",
                    "schema": {"type": "string"},
                }
            },
        },
        **error_responses(404, 409, 422),
    },
)
async def schedule_appointment(
    body: AppointmentCreate,
    response: Response,
    use_case: Annotated[ScheduleAppointment, Depends(get_schedule_appointment_use_case)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AppointmentResponse:
    appointment = await use_case.execute(
        ScheduleAppointmentCommand(
            provider_id=body.provider_id,
            patient_name=body.patient_name,
            patient_email=body.patient_email,
            starts_at=body.starts_at,
            ends_at=body.ends_at,
            reason=body.reason,
        )
    )
    response.headers["Location"] = f"{settings.API_V1_PREFIX}/appointments/{appointment.id}"
    return to_response(appointment)


@router.get(
    "/{appointment_id}",
    response_model=AppointmentResponse,
    summary="Obtener una cita",
    description=(
        "Devuelve la cita con sus `allowed_transitions`, los estados a los que puede pasar "
        "según la máquina de estados. `404` si no existe; `422 validation_error` si el id no "
        "es un UUID."
    ),
    responses=error_responses(404, 422),
)
async def get_appointment(
    appointment_id: AppointmentId,
    use_case: Annotated[GetAppointment, Depends(get_get_appointment_use_case)],
) -> AppointmentResponse:
    return to_response(await use_case.execute(GetAppointmentQuery(appointment_id=appointment_id)))


@router.patch(
    "/{appointment_id}/reschedule",
    response_model=AppointmentResponse,
    summary="Reprogramar una cita",
    description=(
        "Mueve la cita a un nuevo horario con las mismas reglas que al agendar; el "
        "solapamiento ignora la propia cita, así que puede correrse dentro de su horario "
        "anterior. Una cita en estado terminal (`completed`, `cancelled`, `no_show`) no se "
        "puede reprogramar (`invalid_status_transition`). Si alguna regla falla, la cita no "
        "cambia."
    ),
    responses=error_responses(404, 409, 422),
)
async def reschedule_appointment(
    appointment_id: AppointmentId,
    body: AppointmentReschedule,
    use_case: Annotated[RescheduleAppointment, Depends(get_reschedule_appointment_use_case)],
) -> AppointmentResponse:
    appointment = await use_case.execute(
        RescheduleAppointmentCommand(
            appointment_id=appointment_id, starts_at=body.starts_at, ends_at=body.ends_at
        )
    )
    return to_response(appointment)


@router.patch(
    "/{appointment_id}/status",
    response_model=AppointmentResponse,
    summary="Cambiar el estado de una cita",
    description=(
        "Aplica una transición de la máquina de estados: `scheduled` -> `confirmed`, "
        "`cancelled` o `no_show`; `confirmed` -> `completed`, `cancelled` o `no_show`. Una "
        "transición no permitida responde `422 invalid_status_transition`; un valor fuera de "
        "`confirmed`, `completed`, `cancelled` y `no_show` responde `422 validation_error`. "
        "Cancelar una cita libera su horario."
    ),
    responses=error_responses(404, 422),
)
async def change_appointment_status(
    appointment_id: AppointmentId,
    body: AppointmentStatusUpdate,
    use_case: Annotated[ChangeAppointmentStatus, Depends(get_change_appointment_status_use_case)],
) -> AppointmentResponse:
    appointment = await use_case.execute(
        ChangeAppointmentStatusCommand(
            appointment_id=appointment_id, next_status=body.target_status()
        )
    )
    return to_response(appointment)
