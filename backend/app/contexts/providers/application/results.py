"""Outputs of the read use cases that are not a single ``Provider``."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.value_objects import TimeRange


@dataclass(frozen=True, slots=True)
class ProviderPage:
    """One page of ``GET /providers``: ``{items, total, limit, offset}``."""

    items: tuple[Provider, ...]
    total: int
    limit: int
    offset: int


@dataclass(frozen=True, slots=True)
class ProviderAvailability:
    """``GET /providers/{id}/availability``: free slots in UTC, sorted by start."""

    provider_id: UUID
    on_date: date
    timezone: str
    slots: tuple[TimeRange, ...]
