"""Shared database plumbing that can be checked without a database."""

import pytest

from app.shared.config import get_settings
from app.shared.infrastructure.db import (
    Base,
    SqlAlchemyUnitOfWork,
    engine_from_settings,
    engine_options,
)


class _RecordingSession:
    def __init__(self) -> None:
        self.calls: list[str] = []

    async def commit(self) -> None:
        self.calls.append("commit")

    async def rollback(self) -> None:
        self.calls.append("rollback")


async def test_unit_of_work_delegates_to_the_session() -> None:
    session = _RecordingSession()
    uow = SqlAlchemyUnitOfWork(session)  # type: ignore[arg-type]  # duck-typed test double

    await uow.commit()
    await uow.rollback()

    assert session.calls == ["commit", "rollback"]


def test_metadata_uses_stable_constraint_naming_convention() -> None:
    convention = dict(Base.metadata.naming_convention)

    assert convention["pk"] == "pk_%(table_name)s"
    assert convention["fk"] == "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s"
    assert convention["ix"] == "ix_%(column_0_label)s"
    assert convention["ck"] == "ck_%(table_name)s_%(constraint_name)s"


def test_engine_options_for_small_instances_keep_prepared_statements() -> None:
    assert engine_options() == {
        "pool_pre_ping": True,
        "pool_size": 5,
        "max_overflow": 5,
        "connect_args": {},
    }


def test_engine_options_disable_prepared_statements_for_transaction_pooler() -> None:
    options = engine_options(disable_prepared_statements=True)

    connect_args = options["connect_args"]
    assert connect_args["statement_cache_size"] == 0
    assert connect_args["prepared_statement_cache_size"] == 0
    first, second = (connect_args["prepared_statement_name_func"]() for _ in range(2))
    assert first.startswith("__asyncpg_")
    assert first != second


async def test_engine_from_settings_uses_database_url_without_connecting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://u:p@db.example:6543/app")
    monkeypatch.setenv("DB_DISABLE_PREPARED_STATEMENTS", "true")
    get_settings.cache_clear()

    engine = engine_from_settings(get_settings())
    try:
        assert engine.url.host == "db.example"
        assert engine.url.port == 6543
        assert engine.url.database == "app"
    finally:
        await engine.dispose()
