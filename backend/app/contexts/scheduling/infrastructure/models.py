"""ORM models of the ``scheduling`` context. They must match the Alembic migrations exactly.

``appointments.provider_id`` references ``providers.id`` by table name only: this module never
imports the ``providers`` models (both tables share ``Base.metadata``). CHECK names are short
because ``Base``'s naming convention adds the ``ck_appointments_`` prefix. The exclusion
constraint is declared so the metadata documents the whole table, but the migration
(``0001_initial_schema``) remains the source of the schema.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.shared.infrastructure.db import Base

NO_OVERLAP_CONSTRAINT = "appointments_no_overlap"


class AppointmentModel(Base):
    __tablename__ = "appointments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('scheduled', 'confirmed', 'completed', 'cancelled', 'no_show')",
            name="status_valid",
        ),
        CheckConstraint("ends_at > starts_at", name="ends_after_starts"),
        # Explicit name: the "ix" convention would name it after the first column only,
        # colliding with ix_appointments_provider_id.
        Index(
            "ix_appointments_provider_id_starts_at_ends_at", "provider_id", "starts_at", "ends_at"
        ),
        # Final guarantee against double booking (docs/02, "Defensa contra condiciones de
        # carrera"); the repository translates its violation into SlotOverlapError.
        ExcludeConstraint(
            ("provider_id", "="),
            (func.tstzrange(text("starts_at"), text("ends_at"), text("'[)'")), "&&"),
            name=NO_OVERLAP_CONSTRAINT,
            using="gist",
            where=text("status IN ('scheduled', 'confirmed')"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(), primary_key=True)
    provider_id: Mapped[UUID] = mapped_column(
        Uuid(), ForeignKey("providers.id", ondelete="RESTRICT"), index=True
    )
    patient_name: Mapped[str] = mapped_column(String(120))
    patient_email: Mapped[str] = mapped_column(String(180))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(16), index=True)
    reason: Mapped[str | None] = mapped_column(Text())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
