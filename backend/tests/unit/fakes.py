"""Test doubles shared by every context's unit tests.

Context-specific fakes (in-memory repositories, fake gateways) live in
``tests/unit/<context>/fakes.py``.
"""

import re
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from typing import Any

from app.shared.domain.sorting import SortDirection


def natural_key(value: str) -> list[tuple[int, int, str]]:
    """Case-insensitive key that compares digits by value, like the ``natural_es`` collation."""
    parts = re.findall(r"\d+|\D+", value.lower())
    return [(0, int(part), "") if part.isdecimal() else (1, 0, part) for part in parts]


def sort_rows[T](rows: Iterable[T], key: Callable[[T], Any], direction: SortDirection) -> list[T]:
    """Stable sort where rows whose key is ``None`` go last in both directions."""
    items = list(rows)
    present = [row for row in items if key(row) is not None]
    missing = [row for row in items if key(row) is None]
    return sorted(present, key=key, reverse=direction is SortDirection.DESC) + missing


class FixedClock:
    """Clock that returns a fixed instant; ``advance`` moves it forward."""

    def __init__(self, now: datetime) -> None:
        if now.tzinfo is None:
            raise ValueError("FixedClock requires a timezone-aware datetime.")
        self._now = now.astimezone(UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


class FakeUnitOfWork:
    """Records how many times the use case committed or rolled back."""

    def __init__(self) -> None:
        self.commits = 0
        self.rollbacks = 0

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rollbacks += 1
