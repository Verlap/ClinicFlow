"""Initial schema: providers, provider_working_blocks and appointments.

Schema from docs/02-backend-ddd.md ("Tablas", "Tabla appointments" and "Defensa contra
condiciones de carrera"). Constraint and index names follow the naming convention of
``app.shared.infrastructure.db.Base`` so the ORM models compare equal (``alembic check``).
Full CHECK names are wrapped in ``op.f()``: Alembic applies the metadata's ``ck`` convention
to migration operations too, which would otherwise prefix them twice.

Row Level Security is enabled with no policies on every table: the backend connects as the
table owner (RLS does not apply to it), while Supabase's automatic PostgREST API cannot read
or write these tables (docs/01, "Supabase").

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = ("providers", "provider_working_blocks", "appointments")


def upgrade() -> None:
    # Needed by the exclusion constraint (UUID equality inside a GiST index).
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")

    op.create_table(
        "providers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("specialty", sa.String(length=80), nullable=False),
        sa.Column(
            "timezone",
            sa.String(length=64),
            server_default=sa.text("'America/Bogota'"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_providers"),
    )
    op.create_index("ix_providers_specialty", "providers", ["specialty"])

    op.create_table(
        "provider_working_blocks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.SmallInteger(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("slot_minutes", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "weekday BETWEEN 0 AND 6", name=op.f("ck_provider_working_blocks_weekday_range")
        ),
        sa.CheckConstraint(
            "start_time < end_time", name=op.f("ck_provider_working_blocks_start_before_end")
        ),
        sa.CheckConstraint(
            "slot_minutes IN (15, 20, 30, 45, 60)",
            name=op.f("ck_provider_working_blocks_slot_minutes_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["provider_id"],
            ["providers.id"],
            name="fk_provider_working_blocks_provider_id_providers",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_provider_working_blocks"),
    )
    op.create_index(
        "ix_provider_working_blocks_provider_id", "provider_working_blocks", ["provider_id"]
    )

    op.create_table(
        "appointments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("provider_id", sa.Uuid(), nullable=False),
        sa.Column("patient_name", sa.String(length=120), nullable=False),
        sa.Column("patient_email", sa.String(length=180), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('scheduled', 'confirmed', 'completed', 'cancelled', 'no_show')",
            name=op.f("ck_appointments_status_valid"),
        ),
        sa.CheckConstraint("ends_at > starts_at", name=op.f("ck_appointments_ends_after_starts")),
        sa.ForeignKeyConstraint(
            ["provider_id"],
            ["providers.id"],
            name="fk_appointments_provider_id_providers",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_appointments"),
    )
    op.create_index("ix_appointments_provider_id", "appointments", ["provider_id"])
    op.create_index("ix_appointments_status", "appointments", ["status"])
    op.create_index(
        "ix_appointments_provider_id_starts_at_ends_at",
        "appointments",
        ["provider_id", "starts_at", "ends_at"],
    )

    # Final guarantee against double booking under concurrency (docs/02). The repository
    # translates its IntegrityError into SlotOverlapError (409).
    op.execute(
        """
        ALTER TABLE appointments
          ADD CONSTRAINT appointments_no_overlap
          EXCLUDE USING gist (
            provider_id WITH =,
            tstzrange(starts_at, ends_at, '[)') WITH &&
          )
          WHERE (status IN ('scheduled', 'confirmed'))
        """
    )

    for table in _TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")


def downgrade() -> None:
    # btree_gist is left installed: other objects of the database may use it.
    op.drop_table("appointments")
    op.drop_table("provider_working_blocks")
    op.drop_table("providers")
