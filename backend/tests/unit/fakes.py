"""Test doubles shared by every context's unit tests.

Context-specific fakes (in-memory repositories, fake gateways) live in
``tests/unit/<context>/fakes.py``.
"""

from datetime import UTC, datetime, timedelta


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
