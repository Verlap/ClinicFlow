"""Pure availability rules: from weekly working blocks to free UTC slots for one date.

Lives in ``domain/`` because it is business logic of the ``providers`` context (how a
schedule becomes bookable slots) with no I/O. The use case only fetches the provider and
the busy intervals and calls these functions.

Time zone rules (docs/02, steps 3-4):

- Local wall-clock times are attached to the provider's ``ZoneInfo`` with the default
  ``fold=0`` (PEP 495). An ambiguous time (fall-back hour) resolves to its first
  occurrence; a nonexistent time (spring-forward gap) resolves with the offset in force
  before the transition.
- Each block is converted to its UTC bounds first and slots are stepped in real elapsed
  time, so every slot lasts exactly ``slot_minutes`` and slots never overlap, even on
  DST transition days. On regular days this is identical to stepping in local time.
- A slot is kept only if its local start and end fall inside the block's wall-clock
  window on the requested date. That is the same check ``scheduling`` applies before
  accepting an appointment, so availability never offers a slot that booking rejects.
  As a consequence, no slot ever starts at a nonexistent local time.
"""

from collections.abc import Iterable
from datetime import UTC, date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.contexts.providers.domain.value_objects import TimeRange, WorkingBlock


def _local_to_utc(day: date, wall_time: time, zone: ZoneInfo) -> datetime:
    return datetime.combine(day, wall_time, tzinfo=zone).astimezone(UTC)


def local_day_range(on_date: date, zone: ZoneInfo) -> TimeRange:
    """UTC range ``[local 00:00, next local 00:00)`` of ``on_date`` in ``zone``.

    It lasts 23 or 25 hours on DST transition days.
    """
    return TimeRange(
        starts_at=_local_to_utc(on_date, time(0), zone),
        ends_at=_local_to_utc(on_date + timedelta(days=1), time(0), zone),
    )


def _within_block(slot: TimeRange, block: WorkingBlock, on_date: date, zone: ZoneInfo) -> bool:
    local_start = slot.starts_at.astimezone(zone)
    local_end = slot.ends_at.astimezone(zone)
    return (
        local_start.date() == on_date == local_end.date()
        and block.start_time <= local_start.time()
        and local_end.time() <= block.end_time
    )


def generate_slots(
    blocks: Iterable[WorkingBlock], on_date: date, zone: ZoneInfo
) -> list[TimeRange]:
    """Candidate slots (UTC, sorted) of the blocks whose weekday matches ``on_date``.

    The trailing part of a block shorter than ``slot_minutes`` is dropped.
    """
    slots: list[TimeRange] = []
    for block in blocks:
        if block.weekday != on_date.weekday():
            continue
        step = timedelta(minutes=block.slot_minutes)
        cursor = _local_to_utc(on_date, block.start_time, zone)
        block_end = _local_to_utc(on_date, block.end_time, zone)
        while cursor + step <= block_end:
            slot = TimeRange(starts_at=cursor, ends_at=cursor + step)
            if _within_block(slot, block, on_date, zone):
                slots.append(slot)
            cursor += step
    return sorted(slots)


def exclude_unavailable(
    candidates: Iterable[TimeRange], busy: Iterable[TimeRange], now: datetime
) -> list[TimeRange]:
    """Drop slots that overlap a busy interval or that already started.

    Overlap is half-open, so a busy interval that ends exactly when a slot starts does
    not block it. A slot whose start equals ``now`` is still available, matching
    ``scheduling``, which only rejects appointments that start before ``now``.
    """
    if now.tzinfo is None:
        raise ValueError("El instante actual debe incluir zona horaria.")
    busy_ranges = list(busy)
    return sorted(
        slot
        for slot in candidates
        if slot.starts_at >= now and not any(slot.overlaps(other) for other in busy_ranges)
    )
