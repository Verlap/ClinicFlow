"""Immutable inputs of the write use cases (one per endpoint of docs/04)."""

from dataclasses import dataclass
from datetime import time
from uuid import UUID

from app.contexts.providers.domain.entities import DEFAULT_TIMEZONE


@dataclass(frozen=True, slots=True)
class WorkingBlockData:
    """Raw working block as received by the API; the use case builds ``WorkingBlock``."""

    weekday: int
    start_time: time
    end_time: time
    slot_minutes: int


@dataclass(frozen=True, slots=True)
class RegisterProviderCommand:
    """``POST /providers``."""

    full_name: str
    specialty: str
    timezone: str = DEFAULT_TIMEZONE
    working_blocks: tuple[WorkingBlockData, ...] = ()


@dataclass(frozen=True, slots=True)
class ReplaceProviderScheduleCommand:
    """``PUT /providers/{provider_id}/schedule``: replaces the whole schedule."""

    provider_id: UUID
    working_blocks: tuple[WorkingBlockData, ...]


@dataclass(frozen=True, slots=True)
class ChangeProviderStatusCommand:
    """``PATCH /providers/{provider_id}/status``."""

    provider_id: UUID
    is_active: bool
