import { QueryClient } from '@tanstack/react-query';
import { isNetworkError } from './errors.ts';

/** Listings stay fresh for 30 s before a background refetch. */
export const QUERY_STALE_TIME_MS = 30_000;

/** Retries allowed for a query, and only for network errors. */
export const MAX_QUERY_RETRIES = 1;

/**
 * TanStack Query `retry` predicate (`failureCount` is 0 on the first failure). Only requests
 * that never reached the server are retried, once. Responses with an error status (4xx/5xx)
 * are answers, not glitches, and timeouts already waited a full minute, so neither is retried.
 */
export function shouldRetryQuery(failureCount: number, error: unknown): boolean {
  return failureCount < MAX_QUERY_RETRIES && isNetworkError(error);
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { staleTime: QUERY_STALE_TIME_MS, retry: shouldRetryQuery },
      // Mutations are not idempotent: never repeat them behind the user's back.
      mutations: { retry: false },
    },
  });
}
