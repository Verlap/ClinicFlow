"""Ports from ``scheduling`` to other contexts.

``ProviderSnapshot`` and ``WorkingWindow`` are owned by ``scheduling``: the adapter in
``infrastructure/adapters.py`` translates whatever the ``providers`` context returns into them,
so nothing here depends on ``providers``.
"""

from dataclasses import dataclass
from datetime import time
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class WorkingWindow:
    """A weekly working block in the provider's local time."""

    weekday: int  # 0 = Monday ... 6 = Sunday
    start_time: time
    end_time: time


@dataclass(frozen=True, slots=True)
class ProviderSnapshot:
    id: UUID
    is_active: bool
    timezone: str  # IANA name, already validated by the providers context
    working_windows: tuple[WorkingWindow, ...]


class ProviderGateway(Protocol):
    async def get_snapshot(self, provider_id: UUID) -> ProviderSnapshot | None:
        """Return the provider's scheduling-relevant data, or ``None`` if it does not exist."""
        ...

    async def list_ids_by_name(self) -> tuple[UUID, ...]:
        """Ids of every provider, active or not, sorted by provider name."""
        ...
