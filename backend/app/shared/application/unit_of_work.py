"""Unit of Work port: use cases commit or roll back through it, never through a session."""

from typing import Protocol


class UnitOfWork(Protocol):
    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
