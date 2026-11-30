/**
 * User-facing strings of the booking flow (`/appointments/new`). The form, its Zod schema and
 * the tests import them from here, so expected texts are never duplicated.
 */
export const newAppointmentMessages = {
  intro:
    'Elige un profesional, una fecha y un horario disponible, y completa los datos del paciente.',
  scheduleLegend: 'Profesional y horario',
  patientLegend: 'Datos del paciente',
  provider: 'Profesional',
  providerPlaceholder: 'Elige un profesional',
  providersLoading: 'Cargando profesionales...',
  providersError: 'No se pudieron cargar los profesionales. Intenta de nuevo.',
  providersRetry: 'Reintentar',
  noProviders: 'No hay profesionales activos. Registra uno antes de agendar una cita.',
  date: 'Fecha',
  dateHint: (timeZone: string): string =>
    `Desde hoy. Fechas y horas en la zona horaria del profesional (${timeZone}).`,
  slotsPrompt: 'Elige un profesional y una fecha para ver los horarios disponibles.',
  patientName: 'Nombre del paciente',
  patientEmail: 'Correo del paciente',
  reason: 'Motivo de la consulta',
  reasonHint: 'Opcional. Máximo 500 caracteres.',
  submit: 'Agendar cita',
  submitting: 'Agendando...',
  errorTitle: 'No se pudo agendar la cita',
  /** `404` on create: the provider was removed between loading the form and submitting it. */
  providerNotFound: 'El profesional no existe o ya no está disponible. Elige otro.',
  /** Polite announcement made right before redirecting to the new appointment. */
  created: (patientName: string, formattedDateTime: string): string =>
    `Cita creada para ${patientName} el ${formattedDateTime}`,
} as const;

/** Client-side validation texts of the booking form. */
export const newAppointmentValidation = {
  providerRequired: 'Elige un profesional.',
  dateRequired: 'Elige una fecha.',
  dateInvalid: 'Escribe una fecha válida.',
  datePast: 'La fecha no puede ser anterior a hoy.',
  slotRequired: 'Elige un horario disponible.',
  nameRequired: 'Escribe el nombre del paciente.',
  nameTooShort: 'El nombre debe tener al menos 2 caracteres.',
  nameTooLong: 'El nombre puede tener como máximo 120 caracteres.',
  emailRequired: 'Escribe el correo del paciente.',
  emailInvalid: 'Escribe un correo válido, por ejemplo nombre@dominio.com.',
  reasonTooLong: 'El motivo puede tener como máximo 500 caracteres.',
} as const;
