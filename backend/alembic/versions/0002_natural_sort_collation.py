"""Natural sort collation for text columns.

``natural_es`` orders text with the Spanish ICU rules and ``kn-true`` (numeric ordering): digits
are compared by value, so 1, 2, 10 instead of 1, 10, 2. The repositories apply it in their
``ORDER BY`` (``app/shared/infrastructure/sorting.py``); no column changes its own collation.

Revision ID: 0002_natural_sort_collation
Revises: 0001_initial_schema
Create Date: 2026-12-16
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002_natural_sort_collation"
down_revision: str | None = "0001_initial_schema"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "CREATE COLLATION IF NOT EXISTS natural_es (provider = icu, locale = 'es-u-kn-true')"
    )


def downgrade() -> None:
    op.execute("DROP COLLATION IF EXISTS natural_es")
