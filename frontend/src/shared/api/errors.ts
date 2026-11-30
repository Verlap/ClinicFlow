import { apiMessages } from './messages.ts';
import type { components } from './schema';

type ErrorBody = components['schemas']['ErrorBody'];

/** One entry of `error.details`; for `validation_error` it names the offending field. */
export type ApiErrorDetail = components['schemas']['ErrorDetail'];

/**
 * Codes the client itself produces, besides the ones the backend sends
 * (`not_found`, `slot_overlap`, `validation_error`, ...; see docs/04-api-contract.md).
 *
 * Transport failures have no HTTP response, so they use `status` 0:
 * - `network_error`: `fetch` rejected (server unreachable, DNS, CORS, connection reset).
 * - `timeout`: no answer within the client timeout (60 s by default).
 *
 * `unknown_error` (4xx) and `internal_error` (5xx) are used when the server answered with a
 * body that does not follow the error envelope (e.g. an HTML page from a proxy).
 */
export const clientErrorCodes = {
  network: 'network_error',
  timeout: 'timeout',
  unknown: 'unknown_error',
  internal: 'internal_error',
} as const;

interface ApiErrorInit {
  status: number;
  code: string;
  message: string;
  details?: readonly ApiErrorDetail[];
  cause?: unknown;
}

/**
 * Every failure `apiFetch` reports, whether the server answered with an error status or the
 * request never got an answer. `message` is user-facing (Spanish) and safe to show or announce.
 */
export class ApiError extends Error {
  override readonly name = 'ApiError';
  /** HTTP status, or `0` when there was no response (see `clientErrorCodes`). */
  readonly status: number;
  /** Machine-readable code from the contract (`slot_overlap`, `validation_error`, ...). */
  readonly code: string;
  readonly details: readonly ApiErrorDetail[];

  constructor({ status, code, message, details = [], cause }: ApiErrorInit) {
    super(message, cause === undefined ? undefined : { cause });
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export function isApiError(error: unknown): error is ApiError {
  return error instanceof ApiError;
}

/** True when the request never reached the server; the only failure worth retrying. */
export function isNetworkError(error: unknown): error is ApiError {
  return isApiError(error) && error.status === 0 && error.code === clientErrorCodes.network;
}

/** True when the server did not answer within the client timeout. */
export function isTimeoutError(error: unknown): error is ApiError {
  return isApiError(error) && error.status === 0 && error.code === clientErrorCodes.timeout;
}

export function createNetworkError(cause: unknown): ApiError {
  return new ApiError({
    status: 0,
    code: clientErrorCodes.network,
    message: apiMessages.networkError,
    cause,
  });
}

export function createTimeoutError(cause: unknown): ApiError {
  return new ApiError({
    status: 0,
    code: clientErrorCodes.timeout,
    message: apiMessages.timeout,
    cause,
  });
}

/**
 * Builds the `ApiError` for a non-OK response from its raw body text. Bodies that are not the
 * contract envelope `{ error: { code, message, details[] } }` still yield a usable error.
 */
export function apiErrorFromResponse(status: number, bodyText: string): ApiError {
  const body = parseErrorBody(bodyText);
  if (body === null) {
    return new ApiError({
      status,
      code: status >= 500 ? clientErrorCodes.internal : clientErrorCodes.unknown,
      message: apiMessages.unexpectedResponse,
    });
  }
  return new ApiError({ status, code: body.code, message: body.message, details: body.details });
}

function parseErrorBody(bodyText: string): ErrorBody | null {
  let parsed: unknown;
  try {
    parsed = JSON.parse(bodyText);
  } catch {
    return null;
  }
  if (!isRecord(parsed) || !isRecord(parsed.error)) {
    return null;
  }
  const { code, message, details } = parsed.error;
  if (typeof code !== 'string' || typeof message !== 'string') {
    return null;
  }
  return { code, message, details: Array.isArray(details) ? details.filter(isErrorDetail) : [] };
}

function isErrorDetail(value: unknown): value is ApiErrorDetail {
  return isRecord(value) && typeof value.field === 'string' && typeof value.message === 'string';
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}
