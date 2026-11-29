"""Ports of ``providers`` towards other contexts.

``providers`` never imports ``scheduling``. The Phase 3 adapter
(``providers/infrastructure/adapters.py``) implements ``BusySlotsReader`` by calling the
``ListBusySlots`` query of ``scheduling`` and mapping its result to ``BusyInterval``.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class BusyInterval:
    """An occupied, timezone-aware interval ``[starts_at, ends_at)`` of a provider."""

    starts_at: datetime
    ends_at: datetime


class BusySlotsReader(Protocol):
    async def list_busy_intervals(
        self, *, provider_id: UUID, starts_at: datetime, ends_at: datetime
    ) -> Sequence[BusyInterval]:
        """Active (schedule-blocking) appointments of the provider that intersect the
        half-open UTC range ``[starts_at, ends_at)``."""
        ...
