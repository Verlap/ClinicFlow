import { isApiError } from './errors.ts';

/** Announcement texts for API failures (docs/03, "Escenario 3"). */
export const errorMessages = {
  slotOverlap: 'Ese horario ya no está disponible. Elige otro hueco.',
  /** Generic 404; screens pass a specific one ("La cita no existe o fue eliminada."). */
  notFound: 'El recurso no existe o fue eliminado.',
  /** Network failures, timeouts and 5xx. */
  server: 'No se pudo conectar con el servidor. Intenta de nuevo.',
  formErrors: (count: number): string =>
    count === 1
      ? 'El formulario tiene 1 error. Revisa el campo marcado.'
      : `El formulario tiene ${String(count)} errores. Revisa los campos marcados.`,
} as const;

export interface DescribeApiErrorOptions {
  /** Text for a `404` in this screen. */
  notFound?: string;
}

/**
 * The single place that turns a failed request into the text announced (assertive) and shown
 * to the user:
 * - `409 slot_overlap` -> fixed text asking to pick another slot.
 * - `422 validation_error` -> "El formulario tiene N errores..." (N = `details` count).
 * - other `422` (business rules) -> the backend `message`, already user-facing Spanish.
 * - `404` -> `options.notFound` or a generic text.
 * - network, timeout, `5xx`, anything unexpected -> the server/network text.
 */
export function describeApiError(error: unknown, options: DescribeApiErrorOptions = {}): string {
  if (!isApiError(error)) return errorMessages.server;
  if (error.status === 409 && error.code === 'slot_overlap') return errorMessages.slotOverlap;
  if (error.status === 422 && error.code === 'validation_error') {
    return errorMessages.formErrors(Math.max(1, error.details.length));
  }
  if (error.status === 422) return error.message;
  if (error.status === 404) return options.notFound ?? errorMessages.notFound;
  if (error.status >= 400 && error.status < 500) return error.message;
  return errorMessages.server;
}

export function isSlotOverlap(error: unknown): boolean {
  return isApiError(error) && error.status === 409 && error.code === 'slot_overlap';
}

export function isValidationError(error: unknown): boolean {
  return isApiError(error) && error.status === 422 && error.code === 'validation_error';
}

export function isNotFound(error: unknown): boolean {
  return isApiError(error) && error.status === 404;
}
