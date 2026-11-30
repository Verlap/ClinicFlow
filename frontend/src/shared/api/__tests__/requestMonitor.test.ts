import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { requestMonitor, SLOW_REQUEST_MS, type RequestEvent } from '../requestMonitor.ts';

describe('requestMonitor', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('reports a request as slow while it is still pending', () => {
    const listener = vi.fn<(event: RequestEvent) => void>();
    const unsubscribe = requestMonitor.subscribe(listener);

    const settle = requestMonitor.track();
    vi.advanceTimersByTime(SLOW_REQUEST_MS - 1);
    expect(listener).not.toHaveBeenCalled();

    vi.advanceTimersByTime(1);
    expect(listener).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ type: 'slow' }));

    settle();
    expect(listener).toHaveBeenLastCalledWith(
      expect.objectContaining({ type: 'settled', wasSlow: true }),
    );
    unsubscribe();
  });

  it('reports a fast request only when it settles, and only once', () => {
    const listener = vi.fn<(event: RequestEvent) => void>();
    const unsubscribe = requestMonitor.subscribe(listener);

    const settle = requestMonitor.track();
    vi.advanceTimersByTime(100);
    settle();
    settle();
    vi.advanceTimersByTime(SLOW_REQUEST_MS);

    expect(listener).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ type: 'settled', wasSlow: false }),
    );
    unsubscribe();
  });

  it('stops notifying a listener after it unsubscribes', () => {
    const listener = vi.fn<(event: RequestEvent) => void>();
    requestMonitor.subscribe(listener);
    requestMonitor.unsubscribe(listener);

    requestMonitor.track()();

    expect(listener).not.toHaveBeenCalled();
  });
});
