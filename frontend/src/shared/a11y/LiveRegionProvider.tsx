import { useEffect, useMemo, useState, type ReactNode } from 'react';
import {
  ANNOUNCE_WRITE_DELAY_MS,
  DEFAULT_CLEAR_AFTER_MS,
  DEFAULT_POLITENESS,
  joinAnnouncements,
} from './messages.ts';
import { AnnouncerContext, type Announcer, type Politeness } from './useAnnouncer.ts';

const POLITENESS_LEVELS: readonly Politeness[] = ['polite', 'assertive'];

interface RegionState {
  node: HTMLDivElement | null;
  writeTimer: ReturnType<typeof setTimeout> | undefined;
  clearTimer: ReturnType<typeof setTimeout> | undefined;
  /** Message waiting for `writeTimer`, kept so `mode: 'append'` can join onto it. */
  pendingMessage: string | undefined;
}

interface LiveRegionController extends Announcer {
  /** Stable callback ref that attaches the polite region's DOM node. */
  attachPolite: (node: HTMLDivElement | null) => void;
  /** Stable callback ref that attaches the assertive region's DOM node. */
  attachAssertive: (node: HTMLDivElement | null) => void;
  /** Cancels every pending timer. */
  dispose: () => void;
}

/**
 * Imperative core of the provider. Messages are written straight into the region nodes, so an
 * announcement never re-renders the app tree, and every function it returns is stable.
 */
function createLiveRegionController(): LiveRegionController {
  const regions: Record<Politeness, RegionState> = {
    polite: { node: null, writeTimer: undefined, clearTimer: undefined, pendingMessage: undefined },
    assertive: {
      node: null,
      writeTimer: undefined,
      clearTimer: undefined,
      pendingMessage: undefined,
    },
  };

  function cancelTimers(region: RegionState): void {
    clearTimeout(region.writeTimer);
    clearTimeout(region.clearTimer);
    region.writeTimer = undefined;
    region.clearTimer = undefined;
    region.pendingMessage = undefined;
  }

  function emptyRegion(region: RegionState): void {
    cancelTimers(region);
    if (region.node !== null) {
      region.node.textContent = '';
    }
  }

  return {
    attachPolite: (node) => {
      regions.polite.node = node;
    },
    attachAssertive: (node) => {
      regions.assertive.node = node;
    },

    announce: (message, options) => {
      const region = regions[options?.politeness ?? DEFAULT_POLITENESS];
      const clearAfterMs = options?.clearAfterMs ?? DEFAULT_CLEAR_AFTER_MS;
      // 'replace' (default): the last message wins over a pending one. 'append': a message still
      // pending is kept and this one is read after it (action message before a redirect).
      const text =
        options?.mode === 'append' && region.pendingMessage !== undefined
          ? joinAnnouncements(region.pendingMessage, message)
          : message;

      // Emptying first and writing on the next tick makes screen readers read a repeated text
      // again.
      emptyRegion(region);
      region.pendingMessage = text;
      region.writeTimer = setTimeout(() => {
        region.writeTimer = undefined;
        region.pendingMessage = undefined;
        if (region.node === null) {
          return;
        }
        region.node.textContent = text;
        if (clearAfterMs > 0) {
          region.clearTimer = setTimeout(() => {
            emptyRegion(region);
          }, clearAfterMs);
        }
      }, ANNOUNCE_WRITE_DELAY_MS);
    },

    clear: (politeness) => {
      const levels = politeness === undefined ? POLITENESS_LEVELS : [politeness];
      for (const level of levels) {
        emptyRegion(regions[level]);
      }
    },

    dispose: () => {
      for (const level of POLITENESS_LEVELS) {
        cancelTimers(regions[level]);
      }
    },
  };
}

interface LiveRegionProviderProps {
  children: ReactNode;
}

/**
 * Mounted once at the root of the app. Renders the only two `aria-live` regions of the app from
 * the first render and provides `useAnnouncer` to the whole tree.
 */
export function LiveRegionProvider({ children }: LiveRegionProviderProps) {
  const [{ announce, clear, dispose, attachPolite, attachAssertive }] = useState(
    createLiveRegionController,
  );

  const announcer = useMemo<Announcer>(() => ({ announce, clear }), [announce, clear]);

  useEffect(() => dispose, [dispose]);

  return (
    <AnnouncerContext value={announcer}>
      {children}
      <div
        ref={attachPolite}
        data-testid="live-region-polite"
        aria-live="polite"
        aria-atomic="true"
        className="sr-only"
      />
      <div
        ref={attachAssertive}
        data-testid="live-region-assertive"
        aria-live="assertive"
        aria-atomic="true"
        className="sr-only"
      />
    </AnnouncerContext>
  );
}
