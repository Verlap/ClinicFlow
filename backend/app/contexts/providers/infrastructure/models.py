"""ORM models of the ``providers`` context. They must match the Alembic migrations exactly.

Schema: ``alembic/versions/0001_initial_schema.py`` (docs/02, "Tablas"). Constraint and
index names come from the naming convention of ``Base``: CHECKs get short names here
(``weekday_range`` -> ``ck_provider_working_blocks_weekday_range``) and indexes come from
``index=True`` (``ix_providers_specialty``, ``ix_provider_working_blocks_provider_id``).

The models carry no business rules: invariants live in the domain and the mappers translate
between both worlds. Working block row ids are infrastructure-only (the domain value object
has no identity).
"""

from datetime import datetime, time
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Time,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.shared.infrastructure.db import Base


class WorkingBlockModel(Base):
    __tablename__ = "provider_working_blocks"
    __table_args__ = (
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("start_time < end_time", name="start_before_end"),
        CheckConstraint("slot_minutes IN (15, 20, 30, 45, 60)", name="slot_minutes_allowed"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    provider_id: Mapped[UUID] = mapped_column(
        Uuid, ForeignKey("providers.id", ondelete="CASCADE"), index=True
    )
    weekday: Mapped[int] = mapped_column(SmallInteger)
    start_time: Mapped[time] = mapped_column(Time)
    end_time: Mapped[time] = mapped_column(Time)
    slot_minutes: Mapped[int] = mapped_column(SmallInteger)


class ProviderModel(Base):
    __tablename__ = "providers"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    specialty: Mapped[str] = mapped_column(String(80), index=True)
    timezone: Mapped[str] = mapped_column(String(64), server_default=text("'America/Bogota'"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    # Loaded with the provider in the same awaited query (never lazy I/O under asyncio).
    # Assigning a new list deletes the rows left out (delete-orphan); deleting a provider
    # row in SQL removes its blocks through ON DELETE CASCADE (passive_deletes).
    working_blocks: Mapped[list[WorkingBlockModel]] = relationship(
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="selectin",
        order_by=lambda: (
            WorkingBlockModel.weekday,
            WorkingBlockModel.start_time,
            WorkingBlockModel.end_time,
        ),
    )
