"""SQLAlchemy implementation of ``AppointmentRepository``.

It never commits (the Unit of Work does). An appointment that will be modified is loaded with
``get_for_update`` (``SELECT ... FOR UPDATE``), so concurrent changes to it run one after the
other and each one validates the state the previous one left. The row is always locked before
the provider's agenda (step 1). Writes follow three steps:

1. An appointment that occupies the agenda (``scheduled``/``confirmed``) takes a
   transaction-scoped advisory lock on its provider. PostgreSQL can deadlock two concurrent
   inserts that conflict on an exclusion constraint (each inserts its index entry, then waits
   for the other's transaction while checking the constraint), and the victim would get
   ``deadlock_detected`` (a 500). With the lock, the second writer reaches the constraint
   only after the first one committed or rolled back, so it fails immediately and cleanly.
2. ``add``/``update`` flush inside a SAVEPOINT so constraint violations surface here.
3. A violation of ``appointments_no_overlap`` becomes ``SlotOverlapError`` (409); any other
   ``IntegrityError`` is re-raised. Only the savepoint is rolled back, so the request's
   transaction stays usable; the session dependency still rolls everything back because the
   error propagates out of the endpoint.

The exclusion constraint remains the guarantee (it also protects writers that bypass this
repository); the lock only makes concurrent losers fail without a deadlock.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import ARRAY, ColumnElement, Select, Uuid, case, func, literal, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.exceptions import SlotOverlapError
from app.contexts.scheduling.domain.repositories import AppointmentSortField
from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.contexts.scheduling.infrastructure.mappers import to_domain, to_orm
from app.contexts.scheduling.infrastructure.models import NO_OVERLAP_CONSTRAINT, AppointmentModel
from app.shared.domain.sorting import SortDirection
from app.shared.infrastructure.sorting import directed, natural_text

_BLOCKING_STATUSES = tuple(status.value for status in AppointmentStatus if status.blocks_schedule)
_STATUS_RANK = {status.value: rank for rank, status in enumerate(AppointmentStatus)}
_OVERLAP_MESSAGE = "El profesional ya tiene una cita activa en ese horario."
_LOCK_PROVIDER_AGENDA = text("SELECT pg_advisory_xact_lock(:key)")


def agenda_lock_key(provider_id: UUID) -> int:
    """Signed 64-bit advisory-lock key of a provider's agenda (first 8 bytes of its id)."""
    return int.from_bytes(provider_id.bytes[:8], "big", signed=True)


def violated_constraint(error: IntegrityError) -> str | None:
    """Name of the constraint behind ``error``, as reported by the driver if available.

    SQLAlchemy wraps asyncpg's errors; ``driver_exception`` is asyncpg's own exception, which
    carries ``constraint_name``.
    """
    name = getattr(error.driver_exception, "constraint_name", None)
    return name if isinstance(name, str) else None


class SqlAlchemyAppointmentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, appointment_id: UUID) -> Appointment | None:
        model = await self._session.get(AppointmentModel, appointment_id)
        return to_domain(model) if model is not None else None

    async def get_for_update(self, appointment_id: UUID) -> Appointment | None:
        # populate_existing: after waiting for the lock, never answer with a stale loaded copy.
        model = await self._session.get(
            AppointmentModel, appointment_id, with_for_update=True, populate_existing=True
        )
        return to_domain(model) if model is not None else None

    async def add(self, appointment: Appointment) -> None:
        await self._flush(appointment, lambda: self._session.add(to_orm(appointment)))

    async def update(self, appointment: Appointment) -> None:
        model = await self._session.get(AppointmentModel, appointment.id)
        if model is None:
            # Use cases always load before updating; reaching this is a programming error.
            raise LookupError(f"Appointment {appointment.id} is not stored.")
        await self._flush(appointment, lambda: to_orm(appointment, model))

    async def find_overlapping_active(
        self,
        *,
        provider_id: UUID,
        starts_at: datetime,
        ends_at: datetime,
        exclude_id: UUID | None = None,
    ) -> list[Appointment]:
        # Half-open intervals: touching boundaries do not overlap (same as the constraint).
        statement = select(AppointmentModel).where(
            AppointmentModel.provider_id == provider_id,
            AppointmentModel.status.in_(_BLOCKING_STATUSES),
            AppointmentModel.starts_at < ends_at,
            AppointmentModel.ends_at > starts_at,
        )
        if exclude_id is not None:
            statement = statement.where(AppointmentModel.id != exclude_id)
        return await self._all(_ordered(statement))

    async def search(
        self,
        *,
        provider_id: UUID | None = None,
        status: AppointmentStatus | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        sort_by: AppointmentSortField = AppointmentSortField.STARTS_AT,
        sort_dir: SortDirection = SortDirection.ASC,
        provider_order: Sequence[UUID] = (),
        limit: int,
        offset: int,
    ) -> tuple[list[Appointment], int]:
        conditions: list[ColumnElement[bool]] = []
        if provider_id is not None:
            conditions.append(AppointmentModel.provider_id == provider_id)
        if status is not None:
            conditions.append(AppointmentModel.status == status.value)
        if date_from is not None:
            conditions.append(AppointmentModel.starts_at >= date_from)
        if date_to is not None:
            conditions.append(AppointmentModel.starts_at < date_to)

        total = await self._session.scalar(
            select(func.count()).select_from(AppointmentModel).where(*conditions)
        )
        matches = select(AppointmentModel).where(*conditions)
        page = _ordered(matches.order_by(directed(_sort_key(sort_by, provider_order), sort_dir)))
        return await self._all(page.limit(limit).offset(offset)), int(total or 0)

    async def _all(self, statement: Select[AppointmentModel]) -> list[Appointment]:
        models = await self._session.scalars(statement)
        return [to_domain(model) for model in models]

    async def _flush(self, appointment: Appointment, stage: Callable[[], object]) -> None:
        """Lock the agenda if needed, apply ``stage`` and flush it inside a savepoint."""
        if appointment.status.blocks_schedule:
            # Outside the savepoint: the lock must last until the transaction ends.
            await self._session.execute(
                _LOCK_PROVIDER_AGENDA, {"key": agenda_lock_key(appointment.provider_id)}
            )
        try:
            async with self._session.begin_nested():
                stage()
                await self._session.flush()
        except IntegrityError as error:
            if violated_constraint(error) == NO_OVERLAP_CONSTRAINT:
                raise SlotOverlapError(_OVERLAP_MESSAGE) from error
            raise


def _sort_key(sort_by: AppointmentSortField, provider_order: Sequence[UUID]) -> ColumnElement[Any]:
    match sort_by:
        case AppointmentSortField.STARTS_AT:
            return AppointmentModel.starts_at.expression
        case AppointmentSortField.PATIENT_NAME:
            return natural_text(AppointmentModel.patient_name)
        case AppointmentSortField.PROVIDER_NAME:
            return func.array_position(
                literal(list(provider_order), ARRAY(Uuid())), AppointmentModel.provider_id
            )
        case AppointmentSortField.STATUS:
            return case(_STATUS_RANK, value=AppointmentModel.status)


def _ordered(statement: Select[AppointmentModel]) -> Select[AppointmentModel]:
    """Order by start, then id; after any ordering the statement already has."""
    return statement.order_by(AppointmentModel.starts_at, AppointmentModel.id)
