"""Persistence port of the ``scheduling`` context.

Implementations must not commit: the Unit of Work does. All datetimes are timezone-aware
and compared as instants; intervals are half-open ``[starts_at, ends_at)``.
"""

from collections.abc import Sequence
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.shared.domain.sorting import SortDirection


class AppointmentSortField(StrEnum):
    """Orderings a list of appointments supports."""

    STARTS_AT = "starts_at"
    PATIENT_NAME = "patient_name"
    PROVIDER_NAME = "provider_name"
    STATUS = "status"


class AppointmentRepository(Protocol):
    async def get(self, appointment_id: UUID) -> Appointment | None: ...

    async def get_for_update(self, appointment_id: UUID) -> Appointment | None:
        """Like ``get``, but no one else can change the appointment until the transaction ends.

        Every use case that loads an appointment to modify it must use this method: otherwise
        two concurrent changes validate the same old state and the last one wins.
        """
        ...

    async def add(self, appointment: Appointment) -> None: ...

    async def update(self, appointment: Appointment) -> None: ...

    async def find_overlapping_active(
        self,
        *,
        provider_id: UUID,
        starts_at: datetime,
        ends_at: datetime,
        exclude_id: UUID | None = None,
    ) -> list[Appointment]:
        """Appointments of ``provider_id`` in a blocking status overlapping the range.

        Overlap uses half-open intervals (touching boundaries do not overlap). The range may
        be longer than one appointment (e.g. a whole day for busy-slot queries). Results are
        ordered by ``starts_at`` ascending. ``exclude_id`` skips one appointment (reschedule).
        """
        ...

    async def search(
        self,
        *,
        provider_id: UUID | None = None,
        status: AppointmentStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: AppointmentSortField = AppointmentSortField.STARTS_AT,
        sort_dir: SortDirection = SortDirection.ASC,
        provider_order: Sequence[UUID] = (),
        limit: int,
        offset: int,
    ) -> tuple[list[Appointment], int]:
        """One page of appointments matching every given filter, plus the total count.

        ``date_from``/``date_to`` filter ``starts_at`` in ``[date_from, date_to)``. The total
        ignores ``limit``/``offset``.

        Ordered by ``sort_by`` in ``sort_dir``; ties go by ``starts_at`` and id, ascending.
        ``PATIENT_NAME`` ignores case and compares digits by value (2 before 10). ``STATUS``
        follows the life cycle (declaration order of ``AppointmentStatus``). ``PROVIDER_NAME``
        follows ``provider_order``, the provider ids already sorted by name: names belong to
        another context. Providers missing from it go last.
        """
        ...
