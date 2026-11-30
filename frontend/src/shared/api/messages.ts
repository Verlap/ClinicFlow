/**
 * User-facing strings of the HTTP layer. Kept in one place so components, announcements
 * and tests use exactly the same text.
 */
export const apiMessages = {
  /** Announced (polite) and shown in an `Alert` the first time a request is slow. */
  slowServer: 'Conectando con el servidor. La primera carga puede tardar hasta un minuto.',
  /** Announced (polite) when the slow request that triggered the notice settles. */
  serverConnected: 'Conexión establecida',
  /** `ApiError.message` when the request never reached the server. */
  networkError: 'No se pudo conectar con el servidor. Intenta de nuevo.',
  /** `ApiError.message` when the server did not answer within the timeout. */
  timeout: 'El servidor tardó demasiado en responder. Intenta de nuevo.',
  /** `ApiError.message` when the server answered with a body outside the contract. */
  unexpectedResponse: 'El servidor devolvió una respuesta inesperada. Intenta de nuevo.',
} as const;
