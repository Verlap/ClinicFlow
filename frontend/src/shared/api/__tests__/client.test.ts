import { delay, http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { apiUrl } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { apiFetch } from '../client.ts';
import { ApiError, isApiError, isNetworkError, isTimeoutError } from '../errors.ts';
import { apiMessages } from '../messages.ts';
import type { components } from '../schema';

type HealthResponse = components['schemas']['HealthResponse'];
type AppointmentCreate = components['schemas']['AppointmentCreate'];
type ErrorResponse = components['schemas']['ErrorResponse'];

const newAppointment: AppointmentCreate = {
  provider_id: '8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10',
  starts_at: '2026-12-02T15:00:00Z',
  ends_at: '2026-12-02T15:30:00Z',
  patient_name: 'Ana Pérez',
  patient_email: 'ana.perez@example.com',
};

/** Runs `promise`, which must reject, and returns the rejection reason. */
async function rejectionOf(promise: Promise<unknown>): Promise<unknown> {
  try {
    await promise;
  } catch (error) {
    return error;
  }
  throw new Error('Expected the promise to reject');
}

async function apiErrorOf(promise: Promise<unknown>): Promise<ApiError> {
  const error = await rejectionOf(promise);
  if (!isApiError(error)) throw new Error('Expected an ApiError', { cause: error });
  return error;
}

describe('apiFetch', () => {
  it('resolves with the typed JSON body of a successful response', async () => {
    const health = await apiFetch<HealthResponse>('/health');

    expect(health).toEqual({ status: 'ok', version: '0.1.0', environment: 'test' });
  });

  it('sends the query string, the JSON body and the expected headers', async () => {
    let received: { url: URL; body: unknown; headers: Headers; method: string } | undefined;
    server.use(
      http.post(apiUrl('/appointments'), async ({ request }) => {
        received = {
          url: new URL(request.url),
          body: await request.json(),
          headers: request.headers,
          method: request.method,
        };
        return HttpResponse.json({ id: 'a1' }, { status: 201 });
      }),
    );

    const created = await apiFetch<{ id: string }>('/appointments', {
      method: 'POST',
      json: newAppointment,
      query: { notify: true, tag: ['a', 'b'], skipped: undefined, empty: null },
      headers: { 'X-Request-Id': 'req-1' },
    });

    expect(created).toEqual({ id: 'a1' });
    expect(received?.method).toBe('POST');
    expect(received?.url.searchParams.get('notify')).toBe('true');
    expect(received?.url.searchParams.getAll('tag')).toEqual(['a', 'b']);
    expect(received?.url.searchParams.has('skipped')).toBe(false);
    expect(received?.url.searchParams.has('empty')).toBe(false);
    expect(received?.body).toEqual(newAppointment);
    expect(received?.headers.get('Content-Type')).toBe('application/json');
    expect(received?.headers.get('Accept')).toBe('application/json');
    expect(received?.headers.get('X-Request-Id')).toBe('req-1');
  });

  it('does not send Content-Type when there is no body', async () => {
    let contentType: string | null = 'unset';
    server.use(
      http.get(apiUrl('/providers'), ({ request }) => {
        contentType = request.headers.get('Content-Type');
        return HttpResponse.json({ items: [] });
      }),
    );

    await apiFetch('/providers');

    expect(contentType).toBeNull();
  });

  it('resolves with undefined for 204 No Content', async () => {
    server.use(
      http.put(apiUrl('/providers/p1/schedule'), () => new HttpResponse(null, { status: 204 })),
    );

    await expect(
      apiFetch<undefined>('/providers/p1/schedule', { method: 'PUT', json: {} }),
    ).resolves.toBeUndefined();
  });

  it('turns a 409 error envelope into an ApiError', async () => {
    server.use(
      http.post(apiUrl('/appointments'), () =>
        HttpResponse.json<ErrorResponse>(
          {
            error: {
              code: 'slot_overlap',
              message: 'El profesional ya tiene una cita activa en ese horario.',
              details: [],
            },
          },
          { status: 409 },
        ),
      ),
    );

    const error = await apiErrorOf(apiFetch('/appointments', { method: 'POST', json: {} }));

    expect(error).toBeInstanceOf(ApiError);
    expect(error).toBeInstanceOf(Error);
    expect(error.status).toBe(409);
    expect(error.code).toBe('slot_overlap');
    expect(error.message).toBe('El profesional ya tiene una cita activa en ese horario.');
    expect(error.details).toEqual([]);
    expect(isNetworkError(error)).toBe(false);
  });

  it('keeps the field details of a 422 validation_error', async () => {
    const details = [
      { field: 'patient_email', message: 'value is not a valid email address' },
      { field: 'ends_at', message: 'ends_at debe ser posterior a starts_at' },
    ];
    server.use(
      http.post(apiUrl('/appointments'), () =>
        HttpResponse.json<ErrorResponse>(
          {
            error: {
              code: 'validation_error',
              message: 'La petición contiene datos inválidos.',
              details,
            },
          },
          { status: 422 },
        ),
      ),
    );

    const error = await apiErrorOf(apiFetch('/appointments', { method: 'POST', json: {} }));

    expect(error.status).toBe(422);
    expect(error.code).toBe('validation_error');
    expect(error.message).toBe('La petición contiene datos inválidos.');
    expect(error.details).toEqual(details);
  });

  it('builds an internal_error from a 5xx body outside the contract', async () => {
    server.use(
      http.get(apiUrl('/providers'), () =>
        HttpResponse.text('<html>Bad Gateway</html>', { status: 502 }),
      ),
    );

    const error = await apiErrorOf(apiFetch('/providers'));

    expect(error.status).toBe(502);
    expect(error.code).toBe('internal_error');
    expect(error.message).toBe(apiMessages.unexpectedResponse);
    expect(error.details).toEqual([]);
  });

  it('builds an unknown_error from a 4xx JSON body without the envelope', async () => {
    server.use(
      http.get(apiUrl('/providers/p1'), () =>
        HttpResponse.json({ detail: 'Not Found' }, { status: 404 }),
      ),
    );

    const error = await apiErrorOf(apiFetch('/providers/p1'));

    expect(error.status).toBe(404);
    expect(error.code).toBe('unknown_error');
    expect(error.message).toBe(apiMessages.unexpectedResponse);
  });

  it('drops malformed entries of error.details', async () => {
    server.use(
      http.post(apiUrl('/appointments'), () =>
        HttpResponse.json(
          {
            error: {
              code: 'validation_error',
              message: 'La petición contiene datos inválidos.',
              details: [{ field: 'ends_at', message: 'inválido' }, { field: 3 }, 'texto'],
            },
          },
          { status: 422 },
        ),
      ),
    );

    const error = await apiErrorOf(apiFetch('/appointments', { method: 'POST', json: {} }));

    expect(error.details).toEqual([{ field: 'ends_at', message: 'inválido' }]);
  });

  it('rejects with a network error when the request cannot reach the server', async () => {
    server.use(http.get(apiUrl('/providers'), () => HttpResponse.error()));

    const error = await apiErrorOf(apiFetch('/providers'));

    expect(isNetworkError(error)).toBe(true);
    expect(error.status).toBe(0);
    expect(error.code).toBe('network_error');
    expect(error.message).toBe(apiMessages.networkError);
  });

  it('rejects with a timeout error when the server does not answer in time', async () => {
    server.use(
      http.get(apiUrl('/providers'), async () => {
        await delay('infinite');
        return HttpResponse.json({});
      }),
    );

    const error = await apiErrorOf(apiFetch('/providers', { timeoutMs: 50 }));

    expect(isTimeoutError(error)).toBe(true);
    expect(isNetworkError(error)).toBe(false);
    expect(error.status).toBe(0);
    expect(error.code).toBe('timeout');
    expect(error.message).toBe(apiMessages.timeout);
  });

  it('rethrows the caller abort reason instead of reporting a failure', async () => {
    server.use(
      http.get(apiUrl('/providers'), async () => {
        await delay('infinite');
        return HttpResponse.json({});
      }),
    );
    const controller = new AbortController();
    const reason = new DOMException('Cancelled by the caller', 'AbortError');

    const pending = rejectionOf(apiFetch('/providers', { signal: controller.signal }));
    controller.abort(reason);
    const error = await pending;

    expect(error).toBe(reason);
    expect(isApiError(error)).toBe(false);
  });

  it('does not send the request when the caller signal is already aborted', async () => {
    let calls = 0;
    server.use(
      http.get(apiUrl('/providers'), () => {
        calls += 1;
        return HttpResponse.json({});
      }),
    );
    const controller = new AbortController();
    controller.abort();

    const error = await rejectionOf(apiFetch('/providers', { signal: controller.signal }));

    expect(error).toBe(controller.signal.reason);
    expect(calls).toBe(0);
  });
});
