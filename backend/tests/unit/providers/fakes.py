"""Test doubles for the ``providers`` context (no database, no network)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from app.contexts.providers.application.ports import BusyInterval
from app.contexts.providers.domain.entities import Provider


class InMemoryProviderRepository:
    """Dictionary-backed ``ProviderRepository`` that mimics the SQL implementation.

    Ordering mirrors the contract of ``ProviderRepository.search``: case-insensitive
    ``full_name`` ascending, then ``id`` ascending as a stable tie-breaker.
    """

    def __init__(self, providers: Sequence[Provider] = ()) -> None:
        self._items: dict[UUID, Provider] = {provider.id: provider for provider in providers}
        self.added: list[Provider] = []
        self.updated: list[Provider] = []

    async def get(self, provider_id: UUID) -> Provider | None:
        return self._items.get(provider_id)

    async def add(self, provider: Provider) -> None:
        self._items[provider.id] = provider
        self.added.append(provider)

    async def update(self, provider: Provider) -> None:
        if provider.id not in self._items:
            raise KeyError(provider.id)
        self._items[provider.id] = provider
        self.updated.append(provider)

    async def search(
        self,
        *,
        specialty: str | None = None,
        active_only: bool = True,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[Provider], int]:
        matches = [
            provider
            for provider in self._items.values()
            if (not active_only or provider.is_active)
            and (specialty is None or provider.specialty.value.lower() == specialty.lower())
        ]
        matches.sort(key=lambda provider: (provider.full_name.lower(), str(provider.id)))
        return matches[offset : offset + limit], len(matches)


@dataclass(frozen=True, slots=True)
class BusyRangeRequest:
    provider_id: UUID
    starts_at: datetime
    ends_at: datetime


class FakeBusySlotsReader:
    """Returns preconfigured busy intervals and records every range it was asked for."""

    def __init__(self, busy: dict[UUID, list[BusyInterval]] | None = None) -> None:
        self._busy: dict[UUID, list[BusyInterval]] = busy or {}
        self.requests: list[BusyRangeRequest] = []

    def add(self, provider_id: UUID, interval: BusyInterval) -> None:
        self._busy.setdefault(provider_id, []).append(interval)

    async def list_busy_intervals(
        self, *, provider_id: UUID, starts_at: datetime, ends_at: datetime
    ) -> list[BusyInterval]:
        self.requests.append(
            BusyRangeRequest(provider_id=provider_id, starts_at=starts_at, ends_at=ends_at)
        )
        # Same semantics as the real adapter: intervals that intersect [starts_at, ends_at).
        return [
            interval
            for interval in self._busy.get(provider_id, [])
            if interval.starts_at < ends_at and starts_at < interval.ends_at
        ]
