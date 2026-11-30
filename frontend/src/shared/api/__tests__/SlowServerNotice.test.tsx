import { act, render, screen, waitFor } from '@testing-library/react';
import { delay, http, HttpResponse } from 'msw';
import type { ReactNode } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { apiUrl } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { AnnouncerContext, type Announcer } from '../../a11y/useAnnouncer.ts';
import { apiFetch } from '../client.ts';
import { apiMessages } from '../messages.ts';
import { requestMonitor, SLOW_REQUEST_MS } from '../requestMonitor.ts';
import { SlowServerNotice } from '../SlowServerNotice.tsx';
import { resetSlowServerNotice } from '../useSlowServerNotice.ts';

const polite = { politeness: 'polite' };

/** Renders `ui` with a fake announcer, so the test does not depend on `LiveRegionProvider`. */
function renderWithAnnouncer(ui: ReactNode) {
  const announcer = {
    announce: vi.fn<Announcer['announce']>(),
    clear: vi.fn<Announcer['clear']>(),
  };
  render(<AnnouncerContext.Provider value={announcer}>{ui}</AnnouncerContext.Provider>);
  return announcer;
}

beforeEach(() => {
  resetSlowServerNotice();
});

describe('SlowServerNotice (monitor driven, fake timers)', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('stays silent and hidden for requests faster than the threshold', () => {
    const { announce } = renderWithAnnouncer(<SlowServerNotice />);

    const settle = requestMonitor.track();
    act(() => {
      vi.advanceTimersByTime(SLOW_REQUEST_MS - 1);
      settle();
    });

    expect(announce).not.toHaveBeenCalled();
    expect(screen.queryByText(apiMessages.slowServer)).not.toBeInTheDocument();
  });

  it('announces once for concurrent slow requests and closes with the one that opened it', () => {
    const { announce } = renderWithAnnouncer(<SlowServerNotice />);

    const settleFirst = requestMonitor.track();
    const settleSecond = requestMonitor.track();
    act(() => {
      vi.advanceTimersByTime(SLOW_REQUEST_MS);
    });

    expect(announce).toHaveBeenCalledExactlyOnceWith(apiMessages.slowServer, polite);
    expect(screen.getByText(apiMessages.slowServer)).toBeInTheDocument();

    // The second request was slow too, but it did not open the notice.
    act(() => {
      settleSecond();
    });
    expect(announce).toHaveBeenCalledTimes(1);
    expect(screen.getByText(apiMessages.slowServer)).toBeInTheDocument();

    act(() => {
      settleFirst();
    });
    expect(announce).toHaveBeenLastCalledWith(apiMessages.serverConnected, polite);
    expect(announce).toHaveBeenCalledTimes(2);
    expect(screen.queryByText(apiMessages.slowServer)).not.toBeInTheDocument();
  });

  it('does not show the notice again later in the session', () => {
    const { announce } = renderWithAnnouncer(<SlowServerNotice />);

    const settleFirst = requestMonitor.track();
    act(() => {
      vi.advanceTimersByTime(SLOW_REQUEST_MS);
      settleFirst();
    });
    const settleLater = requestMonitor.track();
    act(() => {
      vi.advanceTimersByTime(SLOW_REQUEST_MS * 2);
    });

    expect(screen.queryByText(apiMessages.slowServer)).not.toBeInTheDocument();
    act(() => {
      settleLater();
    });
    expect(announce.mock.calls).toEqual([
      [apiMessages.slowServer, polite],
      [apiMessages.serverConnected, polite],
    ]);
  });
});

describe('SlowServerNotice (cold start through apiFetch and MSW, real timers)', () => {
  it('shows and announces the notice once while a slow request is pending', async () => {
    server.use(
      http.get(apiUrl('/providers'), async () => {
        await delay(3500);
        return HttpResponse.json({ items: [] });
      }),
    );
    const { announce } = renderWithAnnouncer(<SlowServerNotice />);
    expect(screen.queryByText(apiMessages.slowServer)).not.toBeInTheDocument();

    const first = apiFetch('/providers');

    // Visible and announced while the response is still pending.
    expect(await screen.findByText(apiMessages.slowServer, {}, { timeout: 4000 })).toBeVisible();
    expect(announce).toHaveBeenCalledExactlyOnceWith(apiMessages.slowServer, polite);

    await waitFor(
      () => {
        expect(announce).toHaveBeenLastCalledWith(apiMessages.serverConnected, polite);
      },
      { timeout: 2000 },
    );
    expect(screen.queryByText(apiMessages.slowServer)).not.toBeInTheDocument();
    await expect(first).resolves.toEqual({ items: [] });

    // A second slow request in the same session is not announced again.
    await act(async () => {
      await apiFetch('/providers');
    });

    const slowNotices = announce.mock.calls.filter(
      ([message]) => message === apiMessages.slowServer,
    );
    expect(slowNotices).toHaveLength(1);
    expect(announce).toHaveBeenCalledTimes(2);
    expect(screen.queryByText(apiMessages.slowServer)).not.toBeInTheDocument();
  }, 12_000);
});
