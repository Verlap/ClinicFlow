"""Adapters of ``providers`` towards other contexts (implementations of ``ports.py``).

``SchedulingBusySlotsReader`` asks ``scheduling`` for busy time through its published
application query (``ListBusySlots``) and maps the result to ``providers``' own
``BusyInterval``. This module and ``dependencies.py`` are the only places of ``providers``
that import ``scheduling``, and only its application layer plus the concrete repository
the query needs; never its domain, ORM models or tables (docs/02, "Comunicación entre
contextos").
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.contexts.providers.application.ports import BusyInterval
from app.contexts.scheduling.application.queries import ListBusySlotsQuery
from app.contexts.scheduling.application.use_cases import ListBusySlots
from app.contexts.scheduling.infrastructure.repositories import SqlAlchemyAppointmentRepository


class SchedulingBusySlotsReader:
    """``BusySlotsReader`` over the request's session (same transaction as the caller)."""

    def __init__(self, session: AsyncSession) -> None:
        self._list_busy_slots = ListBusySlots(repository=SqlAlchemyAppointmentRepository(session))

    async def list_busy_intervals(
        self, *, provider_id: UUID, starts_at: datetime, ends_at: datetime
    ) -> list[BusyInterval]:
        busy_slots = await self._list_busy_slots.execute(
            ListBusySlotsQuery(provider_id=provider_id, range_start=starts_at, range_end=ends_at)
        )
        return [BusyInterval(starts_at=slot.starts_at, ends_at=slot.ends_at) for slot in busy_slots]
