"""Persistence port of the ``scheduling`` context.

Implementations must not commit: the Unit of Work does. All datetimes are timezone-aware
and compared as instants; intervals are half-open ``[starts_at, ends_at)``.
"""

from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.value_objects import AppointmentStatus


class AppointmentRepository(Protocol):
    async def get(self, appointment_id: UUID) -> Appointment | None: ...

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
        limit: int,
        offset: int,
    ) -> tuple[list[Appointment], int]:
        """One page of appointments matching every given filter, plus the total count.

        ``date_from``/``date_to`` filter ``starts_at`` in ``[date_from, date_to)``. Ordered by
        ``starts_at`` ascending (ties broken by id). The total ignores ``limit``/``offset``.
        """
        ...
