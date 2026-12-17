import { WEEKDAY_NAMES } from '../../shared/lib/dates.ts';
import type { ProviderSortField } from './api.ts';

/** User-facing strings of the providers module, shared by components, router and tests. */
export const providerTitles = {
  list: 'Profesionales',
  create: 'Nuevo profesional',
} as const;

/** Name of a weekday in the API convention (0 = lunes ... 6 = domingo). */
export function weekdayName(weekday: number): string {
  return WEEKDAY_NAMES[weekday] ?? String(weekday);
}

/** Texts of the providers list page (`/providers`). */
export const providerListMessages = {
  intro: 'Consulta los profesionales de la clínica y sus horarios de atención.',
  newProvider: 'Nuevo profesional',
  includeInactive: 'Incluir profesionales inactivos',
  caption: 'Profesionales de la clínica',
  captionWithInactive: 'Profesionales de la clínica, incluidos los inactivos',
  columns: {
    name: 'Nombre',
    specialty: 'Especialidad',
    timezone: 'Zona horaria',
    schedule: 'Horario',
    status: 'Estado',
  },
  active: 'Activo',
  inactive: 'Inactivo',
  noSchedule: 'Sin horario',
  loading: 'Cargando profesionales...',
  found: (count: number): string =>
    count === 1 ? '1 profesional encontrado' : `${String(count)} profesionales encontrados`,
  empty: 'No hay profesionales para mostrar.',
  emptyActiveHint: 'Marca "Incluir profesionales inactivos" para ver también los inactivos.',
  loadErrorTitle: 'No se pudo cargar el listado de profesionales',
  retry: 'Reintentar',
  pagination: 'Paginación de profesionales',
} as const;

/** Column name of each order, for the announcement after sorting. */
export const providerSortLabels: Record<ProviderSortField, string> = {
  full_name: providerListMessages.columns.name,
  specialty: providerListMessages.columns.specialty,
  timezone: providerListMessages.columns.timezone,
  schedule: providerListMessages.columns.schedule,
  status: providerListMessages.columns.status,
};

/** Texts of the registration form (`/providers/new`). */
export const providerFormMessages = {
  fullName: 'Nombre completo',
  specialty: 'Especialidad',
  timezone: 'Zona horaria',
  timezoneHint: 'Los horarios se interpretan en esta zona horaria.',
  submit: 'Registrar profesional',
  submitting: 'Registrando...',
  cancel: 'Volver al listado',
  errorTitle: 'No se pudo registrar el profesional',
  registered: (fullName: string): string => `Profesional ${fullName} registrado`,
} as const;

/** Validation texts of the registration form (client side; the backend sends its own). */
export const providerValidationMessages = {
  fullNameRequired: 'Escribe el nombre completo.',
  fullNameLength: 'El nombre debe tener entre 2 y 120 caracteres.',
  specialtyRequired: 'Escribe la especialidad.',
  specialtyLength: 'La especialidad debe tener entre 2 y 80 caracteres.',
  timezoneRequired: 'Elige una zona horaria.',
  startRequired: 'Indica la hora de inicio.',
  endRequired: 'Indica la hora de fin.',
  timeFormat: 'Usa el formato HH:MM, por ejemplo 08:00.',
  endAtMidnight: 'Un bloque no puede terminar a medianoche: la hora de fin máxima es 23:59.',
  endBeforeStart: 'La hora de fin debe ser posterior a la de inicio.',
  slotMinutes: 'Elige una duración de 15, 20, 30, 45 o 60 minutos.',
  overlap: (weekday: number, start: string, end: string): string =>
    `Se solapa con el bloque de ${start} a ${end} del ${weekdayName(weekday)}.`,
} as const;

/** Texts of the weekly schedule editor. */
export const scheduleMessages = {
  heading: 'Horario semanal',
  hint: 'Agrega los bloques de atención de cada día. Un día sin bloques no ofrece citas. Los bloques de un mismo día no pueden solaparse, pero sí ser contiguos (08:00 a 12:00 y 12:00 a 16:00).',
  noBlocks: 'Sin bloques este día.',
  start: 'Inicio',
  end: 'Fin',
  slotMinutes: 'Duración de cada cita',
  slotOption: (minutes: number): string => `${String(minutes)} min`,
  /*
   * Buttons and block legends show a short visible text and complete it with visually hidden
   * text, so every accessible name is unique and starts with the visible words.
   */
  block: (number: number): string => `Bloque ${String(number)}`,
  ofDay: (weekday: number): string => `del ${weekdayName(weekday)}`,
  addBlock: 'Agregar bloque',
  toDay: (weekday: number): string => `al ${weekdayName(weekday)}`,
  removeBlock: 'Quitar',
  blockOfDay: (number: number, weekday: number): string =>
    `bloque ${String(number)} del ${weekdayName(weekday)}`,
  /** Full accessible names, as tests and screen readers get them. */
  blockGroupName: (number: number, weekday: number): string =>
    `Bloque ${String(number)} del ${weekdayName(weekday)}`,
  addBlockToDay: (weekday: number): string => `Agregar bloque al ${weekdayName(weekday)}`,
  removeBlockOfDay: (number: number, weekday: number): string =>
    `Quitar bloque ${String(number)} del ${weekdayName(weekday)}`,
} as const;
