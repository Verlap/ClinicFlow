import type { AppointmentStatus } from './api.ts';

/** User-facing strings of the appointments module, shared by components, router and tests. */
export const appointmentTitles = {
  list: 'Agenda de citas',
  create: 'Nueva cita',
  detail: 'Detalle de la cita',
} as const;

/** Visible label of each status (the `StatusBadge` text). */
export const statusLabels: Record<AppointmentStatus, string> = {
  scheduled: 'Agendada',
  confirmed: 'Confirmada',
  completed: 'Completada',
  cancelled: 'Cancelada',
  no_show: 'No asistió',
};

export const statusTones = {
  scheduled: 'info',
  confirmed: 'success',
  completed: 'neutral',
  cancelled: 'danger',
  no_show: 'warning',
} as const satisfies Record<AppointmentStatus, string>;

export const slotPickerMessages = {
  legend: (formattedDate: string) => `Horarios disponibles para el ${formattedDate}`,
  loading: 'Buscando horarios disponibles...',
  found: (count: number) =>
    count === 0
      ? 'No hay horarios disponibles para este día.'
      : count === 1
        ? '1 horario disponible.'
        : `${String(count)} horarios disponibles.`,
  empty: 'No hay horarios disponibles para este día. Prueba con otra fecha.',
  error: 'No se pudieron cargar los horarios. Intenta de nuevo.',
  retry: 'Reintentar',
} as const;

export const appointmentErrors = {
  notFound: 'La cita no existe o fue eliminada.',
} as const;
