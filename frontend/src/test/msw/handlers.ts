import { http, HttpResponse } from 'msw';
import type { components } from '../../shared/api/schema';

/** Base URL every handler matches; equals `test.env.VITE_API_URL` in `vite.config.ts`. */
export const API_URL = 'http://localhost:8000/api/v1';

/** Builds an absolute API URL for a handler, e.g. `apiUrl('/providers')`. */
export function apiUrl(path: string): string {
  return `${API_URL}${path}`;
}

type HealthResponse = components['schemas']['HealthResponse'];

/**
 * Default handlers shared by every test. Individual tests override them with
 * `server.use(...)`; `resetHandlers` in `setup.ts` restores these afterwards.
 */
export const handlers = [
  http.get(apiUrl('/health'), () =>
    HttpResponse.json<HealthResponse>({ status: 'ok', version: '0.1.0', environment: 'test' }),
  ),
];
