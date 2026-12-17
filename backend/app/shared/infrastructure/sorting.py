"""SQL building blocks for the ``ORDER BY`` of paginated lists.

``natural_es`` is an ICU collation created by the migration ``0002_natural_sort_collation``. It
follows the Spanish alphabet (accents do not push a name to the end) and compares runs of digits
by value, so "Paciente 2" goes before "Paciente 10".
"""

from typing import Any

from sqlalchemy import ColumnElement, collate, func
from sqlalchemy.orm import InstrumentedAttribute

from app.shared.domain.sorting import SortDirection

NATURAL_COLLATION = "natural_es"


def natural_text(column: InstrumentedAttribute[str]) -> ColumnElement[str]:
    """``column`` compared in natural order, ignoring case."""
    return collate(func.lower(column), NATURAL_COLLATION)


def directed(expression: ColumnElement[Any], direction: SortDirection) -> ColumnElement[Any]:
    """``expression`` in ``direction``; rows without a value go last either way."""
    ordered = expression.desc() if direction is SortDirection.DESC else expression.asc()
    return ordered.nulls_last()
