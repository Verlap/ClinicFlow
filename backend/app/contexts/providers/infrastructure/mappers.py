"""Domain <-> ORM mapping of the ``providers`` context.

- ``to_domain`` rebuilds the aggregate through the ``Provider`` constructor, so stored rows
  are re-validated, blocks are sorted and ``created_at`` is normalized to UTC.
- ``apply_to_model`` writes an aggregate onto a new or an already loaded model. The schedule
  is synchronized by value: rows whose block is still in the schedule are kept (same row id,
  no SQL), rows whose block was removed are dropped (``delete-orphan`` deletes them on
  flush) and missing blocks get new rows. Replacing the schedule therefore replaces the rows
  without touching unchanged ones, and a status change issues no block statements at all.
"""

from datetime import UTC
from uuid import uuid4

from app.contexts.providers.domain.entities import Provider
from app.contexts.providers.domain.value_objects import Specialty, WorkingBlock
from app.contexts.providers.infrastructure.models import ProviderModel, WorkingBlockModel


def _block_to_domain(row: WorkingBlockModel) -> WorkingBlock:
    return WorkingBlock(
        weekday=row.weekday,
        start_time=row.start_time,
        end_time=row.end_time,
        slot_minutes=row.slot_minutes,
    )


def _block_to_row(block: WorkingBlock) -> WorkingBlockModel:
    # The id is set here (not only by the column default) so new rows are complete
    # before the flush.
    return WorkingBlockModel(
        id=uuid4(),
        weekday=block.weekday,
        start_time=block.start_time,
        end_time=block.end_time,
        slot_minutes=block.slot_minutes,
    )


def to_domain(model: ProviderModel) -> Provider:
    return Provider(
        id=model.id,
        full_name=model.full_name,
        specialty=Specialty(model.specialty),
        timezone=model.timezone,
        created_at=model.created_at.astimezone(UTC),
        is_active=model.is_active,
        working_blocks=tuple(_block_to_domain(row) for row in model.working_blocks),
    )


def _sync_blocks(model: ProviderModel, blocks: tuple[WorkingBlock, ...]) -> None:
    existing = {_block_to_domain(row): row for row in model.working_blocks}
    rows = [existing[block] if block in existing else _block_to_row(block) for block in blocks]
    if rows != model.working_blocks:
        model.working_blocks = rows


def apply_to_model(provider: Provider, model: ProviderModel | None = None) -> ProviderModel:
    """Copy ``provider`` onto ``model`` (a new one when omitted) and return it."""
    if model is None:
        model = ProviderModel(id=provider.id, working_blocks=[])
    model.full_name = provider.full_name
    model.specialty = provider.specialty.value
    model.timezone = provider.timezone
    model.is_active = provider.is_active
    model.created_at = provider.created_at
    _sync_blocks(model, provider.working_blocks)
    return model
