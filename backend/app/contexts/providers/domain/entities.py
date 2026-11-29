"""``Provider`` aggregate root."""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import pairwise
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from app.contexts.providers.domain.exceptions import (
    InvalidProviderDataError,
    OverlappingWorkingBlocksError,
)
from app.contexts.providers.domain.value_objects import (
    Specialty,
    WorkingBlock,
    normalize_spaces,
)

DEFAULT_TIMEZONE = "America/Bogota"
FULL_NAME_MIN_LENGTH = 2
FULL_NAME_MAX_LENGTH = 120
TIMEZONE_MAX_LENGTH = 64


def _validate_timezone(name: str) -> str:
    key = name.strip()
    if not key or len(key) > TIMEZONE_MAX_LENGTH:
        raise InvalidProviderDataError(f"La zona horaria '{name}' no es una zona IANA válida.")
    try:
        ZoneInfo(key)
    except (ZoneInfoNotFoundError, ValueError, OSError) as error:
        # OSError: with the tzdata package a region name such as "America" is a directory.
        raise InvalidProviderDataError(
            f"La zona horaria '{name}' no es una zona IANA válida."
        ) from error
    return key


def _normalize_schedule(blocks: Iterable[WorkingBlock]) -> tuple[WorkingBlock, ...]:
    """Sort by (weekday, start, end) and reject overlaps within the same weekday."""
    ordered = tuple(
        sorted(blocks, key=lambda block: (block.weekday, block.start_time, block.end_time))
    )
    # Sorted by start, the first overlap always appears between neighbours: if a block
    # overlapped an earlier, non-adjacent one, the blocks in between would overlap it too.
    for previous, current in pairwise(ordered):
        if previous.overlaps(current):
            raise OverlappingWorkingBlocksError(
                f"Los bloques del {current.weekday_name} se solapan: "
                f"{previous.describe()} y {current.describe()}."
            )
    return ordered


@dataclass(slots=True)
class Provider:
    """Healthcare provider with a weekly schedule.

    ``working_blocks`` is an immutable tuple sorted by weekday and start time, so the
    no-overlap invariant cannot be bypassed by mutating the collection: use
    ``replace_schedule``. An empty schedule is allowed (the provider exists but offers no
    availability and ``scheduling`` rejects appointments as outside working hours).
    """

    full_name: str
    specialty: Specialty
    timezone: str
    created_at: datetime
    is_active: bool = True
    working_blocks: tuple[WorkingBlock, ...] = ()
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        full_name = normalize_spaces(self.full_name)
        if not FULL_NAME_MIN_LENGTH <= len(full_name) <= FULL_NAME_MAX_LENGTH:
            raise InvalidProviderDataError(
                f"El nombre del profesional debe tener entre {FULL_NAME_MIN_LENGTH} y "
                f"{FULL_NAME_MAX_LENGTH} caracteres."
            )
        if self.created_at.tzinfo is None:
            raise InvalidProviderDataError("La fecha de creación debe incluir zona horaria.")
        self.full_name = full_name
        self.timezone = _validate_timezone(self.timezone)
        self.created_at = self.created_at.astimezone(UTC)
        self.working_blocks = _normalize_schedule(self.working_blocks)

    @classmethod
    def register(
        cls,
        *,
        full_name: str,
        specialty: Specialty,
        now: datetime,
        timezone: str = DEFAULT_TIMEZONE,
        working_blocks: Iterable[WorkingBlock] = (),
    ) -> "Provider":
        return cls(
            full_name=full_name,
            specialty=specialty,
            timezone=timezone,
            created_at=now,
            is_active=True,
            working_blocks=tuple(working_blocks),
        )

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    def blocks_for_weekday(self, weekday: int) -> tuple[WorkingBlock, ...]:
        return tuple(block for block in self.working_blocks if block.weekday == weekday)

    def replace_schedule(self, blocks: Iterable[WorkingBlock]) -> None:
        # Validate first: on error the previous schedule stays untouched.
        self.working_blocks = _normalize_schedule(blocks)

    def deactivate(self) -> None:
        """Stop offering availability. Idempotent; existing appointments are untouched."""
        self.is_active = False

    def activate(self) -> None:
        """Offer availability again. Idempotent."""
        self.is_active = True
