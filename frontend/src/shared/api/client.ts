import {
  apiErrorFromResponse,
  createNetworkError,
  createTimeoutError,
  clientErrorCodes,
  ApiError,
} from './errors.ts';
import { apiMessages } from './messages.ts';
import { requestMonitor } from './requestMonitor.ts';

/** Generous on purpose: the free backend can take close to a minute to wake up. */
export const REQUEST_TIMEOUT_MS = 60_000;

type QueryValue = string | number | boolean;

/** Query string parameters; `null`/`undefined` are skipped and arrays repeat the key. */
export type QueryParams = Record<string, QueryValue | readonly QueryValue[] | null | undefined>;

export interface ApiFetchOptions extends Omit<RequestInit, 'body' | 'signal'> {
  /** Serialized with `JSON.stringify`; also sets `Content-Type: application/json`. */
  json?: unknown;
  query?: QueryParams;
  /** Caller cancellation (e.g. TanStack Query's `signal`). */
  signal?: AbortSignal | undefined;
  /** Overrides `REQUEST_TIMEOUT_MS`. */
  timeoutMs?: number;
}

/**
 * Typed `fetch` against the FastAPI backend (`VITE_API_URL`). `path` is relative to the API
 * base, e.g. `'/providers'`.
 *
 * - Resolves with the parsed JSON body, or `undefined` for empty bodies (204).
 * - Rejects with `ApiError` for non-OK responses (contract envelope), network failures
 *   (`status` 0, `network_error`) and timeouts (`status` 0, `timeout`).
 * - When the caller's `signal` aborts, rejects with the signal's `reason` untouched, so
 *   cancellation is not mistaken for a failure.
 * - Reports every request to `requestMonitor` (slow request notice).
 */
export async function apiFetch<T>(path: string, options: ApiFetchOptions = {}): Promise<T> {
  const {
    json,
    query,
    signal: callerSignal,
    timeoutMs = REQUEST_TIMEOUT_MS,
    headers: initHeaders,
    ...init
  } = options;

  const headers = new Headers(initHeaders);
  if (!headers.has('Accept')) headers.set('Accept', 'application/json');
  const body = json === undefined ? null : JSON.stringify(json);
  if (body !== null && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const controller = new AbortController();
  // Distinguishes our own timeout from a caller cancellation once the fetch rejects.
  const timeoutReason = new DOMException('Request timed out', 'TimeoutError');
  const timeoutId = setTimeout(() => {
    controller.abort(timeoutReason);
  }, timeoutMs);
  const forwardAbort = () => {
    controller.abort(callerSignal?.reason);
  };
  if (callerSignal?.aborted === true) controller.abort(callerSignal.reason);
  callerSignal?.addEventListener('abort', forwardAbort, { once: true });

  const settle = requestMonitor.track();
  try {
    let response: Response;
    let text: string;
    try {
      response = await fetch(buildUrl(path, query), {
        ...init,
        headers,
        body,
        signal: controller.signal,
      });
      // The body is read under the same timeout: a stalled stream is a timeout too.
      text = await response.text();
    } catch (error) {
      if (controller.signal.reason === timeoutReason) throw createTimeoutError(error);
      if (callerSignal?.aborted === true) throw callerSignal.reason;
      throw createNetworkError(error);
    }

    if (!response.ok) throw apiErrorFromResponse(response.status, text);
    if (text === '') return undefined as T;
    try {
      return JSON.parse(text) as T;
    } catch (error) {
      throw new ApiError({
        status: response.status,
        code: clientErrorCodes.unknown,
        message: apiMessages.unexpectedResponse,
        cause: error,
      });
    }
  } finally {
    clearTimeout(timeoutId);
    callerSignal?.removeEventListener('abort', forwardAbort);
    settle();
  }
}

function buildUrl(path: string, query: QueryParams | undefined): string {
  const base: string = import.meta.env.VITE_API_URL;
  const url = new URL(`${base.replace(/\/+$/, '')}${path}`);
  if (query !== undefined) {
    for (const [key, value] of Object.entries(query)) {
      if (value === null || value === undefined) continue;
      const values: readonly QueryValue[] = Array.isArray(value) ? value : [value];
      for (const item of values) url.searchParams.append(key, String(item));
    }
  }
  return url.toString();
}
