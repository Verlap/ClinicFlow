/** A request pending longer than this is considered slow (backend cold start). */
export const SLOW_REQUEST_MS = 3000;

export type RequestEvent =
  /** Emitted while the request is still pending, once it has lasted `SLOW_REQUEST_MS`. */
  | { type: 'slow'; requestId: number }
  /** Emitted once per request when it resolves, fails or is aborted. */
  | { type: 'settled'; requestId: number; durationMs: number; wasSlow: boolean };

export type RequestListener = (event: RequestEvent) => void;

const listeners = new Set<RequestListener>();
let nextRequestId = 1;

function emit(event: RequestEvent): void {
  for (const listener of listeners) {
    listener(event);
  }
}

/**
 * Module-level monitor of the requests made through `apiFetch`. It knows nothing about React;
 * `useSlowServerNotice` subscribes to it.
 */
export const requestMonitor = {
  /** Registers a listener and returns the function that unsubscribes it. */
  subscribe(listener: RequestListener): () => void {
    listeners.add(listener);
    return () => {
      requestMonitor.unsubscribe(listener);
    };
  },

  unsubscribe(listener: RequestListener): void {
    listeners.delete(listener);
  },

  /**
   * Starts tracking one request. A timer fires the `slow` event while the request is still
   * pending; the returned function must be called exactly once when the request settles.
   */
  track(): () => void {
    const requestId = nextRequestId++;
    const startedAt = performance.now();
    let wasSlow = false;
    let settled = false;

    const slowTimer = setTimeout(() => {
      wasSlow = true;
      emit({ type: 'slow', requestId });
    }, SLOW_REQUEST_MS);

    return () => {
      if (settled) return;
      settled = true;
      clearTimeout(slowTimer);
      emit({ type: 'settled', requestId, durationMs: performance.now() - startedAt, wasSlow });
    };
  },
};
