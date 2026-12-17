"""Inputs and read models of the query use cases."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.repositories import AppointmentSortField
from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.shared.domain.sorting import SortDirection

DEFAULT_PAGE_LIMIT = 20
MAX_PAGE_LIMIT = 100


@dataclass(frozen=True, slots=True, kw_only=True)
class GetAppointmentQuery:
    appointment_id: UUID


@dataclass(frozen=True, slots=True, kw_only=True)
class ListAppointmentsQuery:
    """Filters for ``GET /appointments``; dates filter ``starts_at`` in ``[from, to)``."""

    provider_id: UUID | None = None
    status: AppointmentStatus | None = None
    date_from: datetime | None = None
    date_to: datetime | None = None
    sort_by: AppointmentSortField = AppointmentSortField.STARTS_AT
    sort_dir: SortDirection = SortDirection.ASC
    limit: int = DEFAULT_PAGE_LIMIT
    offset: int = 0


@dataclass(frozen=True, slots=True, kw_only=True)
class ListBusySlotsQuery:
    """Busy time of a provider within ``[range_start, range_end)`` (any length)."""

    provider_id: UUID
    range_start: datetime
    range_end: datetime


@dataclass(frozen=True, slots=True, kw_only=True)
class AppointmentPage:
    items: tuple[Appointment, ...]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True, slots=True, kw_only=True)
class BusySlot:
    """Published read model for the ``providers`` adapter: an occupied UTC interval.

    A plain DTO (not the ``TimeSlot`` value object) so the other context's adapter depends
    only on this application-level contract, never on ``scheduling`` domain types.
    """

    starts_at: datetime
    ends_at: datetime
