import { http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { apiUrl } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { apiFetch } from '../client.ts';
import { ApiError, createNetworkError, createTimeoutError } from '../errors.ts';
import { createQueryClient, QUERY_STALE_TIME_MS, shouldRetryQuery } from '../queryClient.ts';

function httpError(status: number, code: string): ApiError {
  return new ApiError({ status, code, message: 'Error' });
}

describe('shouldRetryQuery', () => {
  it('retries a network error once', () => {
    const error = createNetworkError(new TypeError('fetch failed'));

    expect(shouldRetryQuery(0, error)).toBe(true);
    expect(shouldRetryQuery(1, error)).toBe(false);
  });

  it.each([
    [404, 'not_found'],
    [409, 'slot_overlap'],
    [422, 'validation_error'],
    [500, 'internal_error'],
  ])('never retries an HTTP %i response', (status, code) => {
    expect(shouldRetryQuery(0, httpError(status, code))).toBe(false);
  });

  it('does not retry timeouts or errors that are not ApiError', () => {
    expect(shouldRetryQuery(0, createTimeoutError(null))).toBe(false);
    expect(shouldRetryQuery(0, new Error('boom'))).toBe(false);
  });
});

describe('createQueryClient', () => {
  it('uses the agreed defaults', () => {
    const { queries, mutations } = createQueryClient().getDefaultOptions();

    expect(queries?.staleTime).toBe(QUERY_STALE_TIME_MS);
    expect(queries?.retry).toBe(shouldRetryQuery);
    expect(mutations?.retry).toBe(false);
  });

  it('repeats a query exactly once after a network error', async () => {
    let calls = 0;
    server.use(
      http.get(apiUrl('/providers'), () => {
        calls += 1;
        return HttpResponse.error();
      }),
    );
    const client = createQueryClient();

    await expect(
      client.query({
        queryKey: ['providers'],
        queryFn: ({ signal }) => apiFetch('/providers', { signal }),
        retryDelay: 0,
      }),
    ).rejects.toMatchObject({ code: 'network_error' });
    expect(calls).toBe(2);
  });

  it('does not repeat a query that got a 4xx answer', async () => {
    let calls = 0;
    server.use(
      http.get(apiUrl('/providers/p1'), () => {
        calls += 1;
        return HttpResponse.json(
          { error: { code: 'not_found', message: 'No existe.', details: [] } },
          { status: 404 },
        );
      }),
    );
    const client = createQueryClient();

    await expect(
      client.query({
        queryKey: ['providers', 'p1'],
        queryFn: ({ signal }) => apiFetch('/providers/p1', { signal }),
        retryDelay: 0,
      }),
    ).rejects.toMatchObject({ status: 404, code: 'not_found' });
    expect(calls).toBe(1);
  });
});
