import { act, renderHook, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LiveRegionProvider } from '../LiveRegionProvider.tsx';
import { ANNOUNCE_WRITE_DELAY_MS, DEFAULT_LOADING_DELAY_MS } from '../messages.ts';
import {
  useLoadingAnnouncement,
  type LoadingAnnouncementOptions,
} from '../useLoadingAnnouncement.ts';

const LOADING = 'Cargando citas...';
const DONE = '12 citas encontradas';

interface HookProps {
  isLoading: boolean;
  options: LoadingAnnouncementOptions;
}

function renderLoading(initialProps: HookProps) {
  return renderHook(
    ({ isLoading, options }: HookProps) => {
      useLoadingAnnouncement(isLoading, options);
    },
    { initialProps, wrapper: LiveRegionProvider },
  );
}

function politeRegion(): HTMLElement {
  return screen.getByTestId('live-region-polite');
}

function advance(ms: number): void {
  act(() => {
    vi.advanceTimersByTime(ms);
  });
}

describe('useLoadingAnnouncement', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('announces nothing on an idle mount', () => {
    renderLoading({ isLoading: false, options: { loadingMessage: LOADING, doneMessage: DONE } });

    advance(DEFAULT_LOADING_DELAY_MS * 10);

    expect(politeRegion()).toBeEmptyDOMElement();
  });

  it('does not announce loads shorter than delayMs', () => {
    const { rerender } = renderLoading({ isLoading: true, options: { loadingMessage: LOADING } });

    advance(DEFAULT_LOADING_DELAY_MS - 1);
    rerender({ isLoading: false, options: { loadingMessage: LOADING } });
    advance(DEFAULT_LOADING_DELAY_MS * 10);

    expect(politeRegion()).toBeEmptyDOMElement();
  });

  it('announces the done message after a short load', () => {
    const options = { loadingMessage: LOADING, doneMessage: DONE };
    const { rerender } = renderLoading({ isLoading: true, options });

    advance(DEFAULT_LOADING_DELAY_MS - 1);
    rerender({ isLoading: false, options });
    advance(ANNOUNCE_WRITE_DELAY_MS);

    expect(politeRegion().textContent).toBe(DONE);
  });

  it('announces long loads and then the done message', () => {
    const options = { loadingMessage: LOADING, doneMessage: DONE };
    const { rerender } = renderLoading({ isLoading: true, options });

    advance(DEFAULT_LOADING_DELAY_MS + ANNOUNCE_WRITE_DELAY_MS);
    expect(politeRegion().textContent).toBe(LOADING);

    rerender({ isLoading: false, options });
    advance(ANNOUNCE_WRITE_DELAY_MS);
    expect(politeRegion().textContent).toBe(DONE);
  });

  it('honours a custom delayMs', () => {
    const options = { loadingMessage: LOADING, delayMs: 1000 };
    renderLoading({ isLoading: true, options });

    advance(DEFAULT_LOADING_DELAY_MS + ANNOUNCE_WRITE_DELAY_MS);
    expect(politeRegion()).toBeEmptyDOMElement();

    advance(1000);
    expect(politeRegion().textContent).toBe(LOADING);
  });

  it('uses the latest options without restarting the loading timer', () => {
    const { rerender } = renderLoading({
      isLoading: true,
      options: { loadingMessage: LOADING, doneMessage: () => '0 citas encontradas' },
    });

    advance(DEFAULT_LOADING_DELAY_MS - 100);
    // A new options object on every render must not reset the delay.
    rerender({
      isLoading: true,
      options: { loadingMessage: LOADING, doneMessage: () => DONE },
    });
    advance(100 + ANNOUNCE_WRITE_DELAY_MS);
    expect(politeRegion().textContent).toBe(LOADING);

    rerender({
      isLoading: false,
      options: { loadingMessage: LOADING, doneMessage: () => DONE },
    });
    advance(ANNOUNCE_WRITE_DELAY_MS);
    expect(politeRegion().textContent).toBe(DONE);
  });

  it('clears its pending timer on unmount', () => {
    const { unmount } = renderLoading({ isLoading: true, options: { loadingMessage: LOADING } });

    unmount();

    expect(vi.getTimerCount()).toBe(0);
  });
});
