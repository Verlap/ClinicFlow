"""Test doubles for the ``scheduling`` context (no database, no network)."""

import copy
from collections.abc import Sequence
from datetime import datetime
from uuid import UUID

from app.contexts.scheduling.application.ports import ProviderGateway, ProviderSnapshot
from app.contexts.scheduling.domain.entities import Appointment
from app.contexts.scheduling.domain.repositories import AppointmentRepository, AppointmentSortField
from app.contexts.scheduling.domain.value_objects import AppointmentStatus
from app.shared.domain.sorting import SortDirection
from tests.unit.fakes import natural_key, sort_rows


class InMemoryAppointmentRepository:
    """Faithful in-memory implementation of ``AppointmentRepository``.

    It stores and returns deep copies, like a real database round-trip: mutating an entity
    obtained from ``get`` does not change what is stored until ``add``/``update`` is called.
    """

    def __init__(self) -> None:
        self._rows: dict[UUID, Appointment] = {}
        self.added: list[UUID] = []
        self.updated: list[UUID] = []
        self.locked: list[UUID] = []

    def seed(self, *appointments: Appointment) -> None:
        """Store appointments directly, bypassing the call log (test setup)."""
        for appointment in appointments:
            self._rows[appointment.id] = copy.deepcopy(appointment)

    def stored(self, appointment_id: UUID) -> Appointment:
        """Return a copy of what is currently stored (test assertions)."""
        return copy.deepcopy(self._rows[appointment_id])

    def __len__(self) -> int:
        return len(self._rows)

    async def get(self, appointment_id: UUID) -> Appointment | None:
        row = self._rows.get(appointment_id)
        return copy.deepcopy(row) if row is not None else None

    async def get_for_update(self, appointment_id: UUID) -> Appointment | None:
        self.locked.append(appointment_id)
        return await self.get(appointment_id)

    async def add(self, appointment: Appointment) -> None:
        if appointment.id in self._rows:
            raise AssertionError(f"Duplicate appointment id {appointment.id}")
        self._rows[appointment.id] = copy.deepcopy(appointment)
        self.added.append(appointment.id)

    async def update(self, appointment: Appointment) -> None:
        if appointment.id not in self._rows:
            raise AssertionError(f"Unknown appointment id {appointment.id}")
        self._rows[appointment.id] = copy.deepcopy(appointment)
        self.updated.append(appointment.id)

    async def find_overlapping_active(
        self,
        *,
        provider_id: UUID,
        starts_at: datetime,
        ends_at: datetime,
        exclude_id: UUID | None = None,
    ) -> list[Appointment]:
        matches = [
            row
            for row in self._rows.values()
            if row.provider_id == provider_id
            and row.status.blocks_schedule
            and row.id != exclude_id
            # Half-open intervals [start, end): touching boundaries do not overlap.
            and row.time_slot.starts_at < ends_at
            and starts_at < row.time_slot.ends_at
        ]
        return [copy.deepcopy(row) for row in _ordered(matches)]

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
        matches = [
            row
            for row in self._rows.values()
            if (provider_id is None or row.provider_id == provider_id)
            and (status is None or row.status == status)
            and (date_from is None or row.time_slot.starts_at >= date_from)
            and (date_to is None or row.time_slot.starts_at < date_to)
        ]

        def sort_value(row: Appointment) -> object:
            match sort_by:
                case AppointmentSortField.STARTS_AT:
                    return row.time_slot.starts_at
                case AppointmentSortField.PATIENT_NAME:
                    return natural_key(row.patient.name)
                case AppointmentSortField.PROVIDER_NAME:
                    known = row.provider_id in provider_order
                    return provider_order.index(row.provider_id) if known else None
                case AppointmentSortField.STATUS:
                    return list(AppointmentStatus).index(row.status)

        ordered = sort_rows(_ordered(matches), sort_value, sort_dir)
        page = ordered[offset : offset + limit]
        return [copy.deepcopy(row) for row in page], len(ordered)


def _ordered(rows: list[Appointment]) -> list[Appointment]:
    # Ascending by start; id as a tie-breaker keeps pagination deterministic.
    return sorted(rows, key=lambda row: (row.time_slot.starts_at, str(row.id)))


class FakeProviderGateway:
    """Returns pre-registered snapshots and records which providers were requested.

    ``ids_by_name`` is what ``list_ids_by_name`` answers; ``name_lookups`` counts its calls.
    """

    def __init__(self, *snapshots: ProviderSnapshot, ids_by_name: Sequence[UUID] = ()) -> None:
        self.ids_by_name = tuple(ids_by_name)
        self.name_lookups = 0
        self._snapshots = {snapshot.id: snapshot for snapshot in snapshots}
        self.requested: list[UUID] = []

    def register(self, snapshot: ProviderSnapshot) -> None:
        self._snapshots[snapshot.id] = snapshot

    async def get_snapshot(self, provider_id: UUID) -> ProviderSnapshot | None:
        self.requested.append(provider_id)
        return self._snapshots.get(provider_id)

    async def list_ids_by_name(self) -> tuple[UUID, ...]:
        self.name_lookups += 1
        return self.ids_by_name


# Static conformance checks: mypy fails here if a fake drifts from its Protocol.
_repository_check: AppointmentRepository = InMemoryAppointmentRepository()
_gateway_check: ProviderGateway = FakeProviderGateway()
