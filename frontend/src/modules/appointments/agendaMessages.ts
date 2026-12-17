import type { AppointmentSortField, AppointmentStatus, StatusChangeTarget } from './api.ts';
import { statusLabels } from './messages.ts';

/**
 * User-facing strings of the agenda (list) and the appointment detail. Components and tests
 * import from here so the expected announcements are never duplicated (docs/03, "Convenciones").
 */

/** Shared label of buttons while a mutation is in flight. */
export const PENDING_LABEL = 'Guardando...';

export const agendaMessages = {
  intro: 'Consulta y gestiona las citas de los profesionales de la clínica.',
  newAppointment: 'Nueva cita',
  resultsLabel: 'Resultados de la agenda',
  loading: 'Cargando citas...',
  /** Announced (polite) when a user action changes the visible results. */
  resultCount: (count: number): string =>
    count === 0
      ? 'No se encontraron citas'
      : count === 1
        ? '1 cita encontrada'
        : `${String(count)} citas encontradas`,
  empty: 'No hay citas que coincidan con los filtros. Prueba con otros filtros o límpialos.',
  pagination: 'Paginación de citas',
  retry: 'Reintentar',
  /** Shown while providers load or when the provider is not in the list. */
  unknownProvider: 'Profesional no disponible',
} as const;

export const filterMessages = {
  heading: 'Filtrar citas',
  status: 'Estado',
  allStatuses: 'Todos los estados',
  provider: 'Profesional',
  allProviders: 'Todos los profesionales',
  inactiveProvider: (name: string): string => `${name} (inactivo)`,
  from: 'Desde',
  to: 'Hasta',
  submit: 'Filtrar',
  clear: 'Limpiar filtros',
  invalidRange: 'La fecha "Hasta" debe ser igual o posterior a la fecha "Desde".',
} as const;

export const tableMessages = {
  caption: (total: number): string =>
    total === 1 ? 'Citas (1 en total)' : `Citas (${String(total)} en total)`,
  columns: {
    dateTime: 'Fecha y hora',
    patient: 'Paciente',
    provider: 'Profesional',
    status: 'Estado',
    actions: 'Acciones',
  },
  viewLink: 'Ver cita',
  /** Unique accessible name of each row link; starts with the visible text (WCAG 2.5.3). */
  viewLinkLabel: (patientName: string, dateTime: string): string =>
    `Ver cita de ${patientName}, ${dateTime}`,
} as const;

/** Column name of each order, for the announcement after sorting. */
export const sortLabels: Record<AppointmentSortField, string> = {
  starts_at: tableMessages.columns.dateTime,
  patient_name: tableMessages.columns.patient,
  provider_name: tableMessages.columns.provider,
  status: tableMessages.columns.status,
};

export const detailMessages = {
  loading: 'Cargando cita...',
  backToAgenda: 'Volver a la agenda',
  retry: 'Reintentar',
  summaryHeading: 'Datos de la cita',
  patient: 'Paciente',
  email: 'Correo electrónico',
  provider: 'Profesional',
  dateTime: 'Fecha y hora',
  reason: 'Motivo',
  noReason: 'Sin motivo registrado',
  statusHeading: 'Estado de la cita',
  currentStatus: 'Estado actual:',
  actionsLabel: 'Cambiar estado',
  finalStatus: 'Esta cita ya no admite cambios de estado ni reprogramación.',
} as const;

/** Button text of each status transition. */
export const statusActionLabels: Record<StatusChangeTarget, string> = {
  confirmed: 'Confirmar cita',
  completed: 'Marcar como completada',
  cancelled: 'Cancelar cita',
  no_show: 'Marcar como no asistió',
};

/** Polite announcement after a successful status change. */
export const statusChangedMessages: Record<StatusChangeTarget, string> = {
  confirmed: 'La cita quedó confirmada',
  completed: 'La cita quedó completada',
  cancelled: 'La cita quedó cancelada',
  no_show: 'La cita quedó marcada como no asistida',
};

/** Narrows a raw value (query string, `<select>`) to a known appointment status. */
export function isAppointmentStatus(value: string): value is AppointmentStatus {
  return Object.hasOwn(statusLabels, value);
}

/** Narrows an `allowed_transitions` entry to a status the API accepts in `PATCH /status`. */
export function isStatusChangeTarget(status: AppointmentStatus): status is StatusChangeTarget {
  return Object.hasOwn(statusActionLabels, status);
}

export const rescheduleMessages = {
  heading: 'Reprogramar la cita',
  /** Disclosure button that shows or hides the form (`aria-expanded`). */
  toggle: 'Cambiar fecha y hora',
  dateLabel: 'Nueva fecha',
  dateHint: 'Los horarios se muestran en la zona horaria del profesional.',
  dateRequired: 'Elige una fecha válida.',
  slotRequired: 'Elige un horario disponible.',
  submit: 'Reprogramar cita',
  /** Polite announcement; `dateTime` comes from `formatDateTime` in the provider zone. */
  success: (dateTime: string): string => `Cita reprogramada para el ${dateTime}`,
} as const;
