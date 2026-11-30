import { useEffect, useEffectEvent, useRef } from 'react';
import { DEFAULT_LOADING_DELAY_MS } from './messages.ts';
import { useAnnouncer } from './useAnnouncer.ts';

export interface LoadingAnnouncementOptions {
  /** Announced (polite) only when loading lasts longer than `delayMs`. Example: "Cargando citas...". */
  loadingMessage: string;
  /** Announced (polite) every time loading ends, even if the loading message was never read. */
  doneMessage?: string | (() => string);
  /** Defaults to 400 ms; avoids noise on near-instant responses. */
  delayMs?: number;
}

/**
 * Scenario 2 of the live-region system (docs/03). The latest options are always used through
 * effect events, so passing a new object (or a new `doneMessage` function) on every render does
 * not restart the loading timer.
 */
export function useLoadingAnnouncement(
  isLoading: boolean,
  options: LoadingAnnouncementOptions,
): void {
  const { announce } = useAnnouncer();
  const delayMs = options.delayMs ?? DEFAULT_LOADING_DELAY_MS;
  // Only a loading -> idle transition announces the done message; never the initial idle mount.
  const wasLoading = useRef(false);

  const announceLoading = useEffectEvent(() => {
    announce(options.loadingMessage);
  });

  const announceDone = useEffectEvent(() => {
    const { doneMessage } = options;
    if (doneMessage !== undefined) {
      announce(typeof doneMessage === 'function' ? doneMessage() : doneMessage);
    }
  });

  useEffect(() => {
    if (!isLoading) {
      if (wasLoading.current) {
        wasLoading.current = false;
        announceDone();
      }
      return undefined;
    }

    wasLoading.current = true;
    const timer = setTimeout(() => {
      announceLoading();
    }, delayMs);
    return () => {
      clearTimeout(timer);
    };
  }, [isLoading, delayMs]);
}
