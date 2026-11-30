import { createContext, useContext } from 'react';

/**
 * Contract of the centralized live-region system (see docs/03, "Sistema centralizado LiveRegion").
 * `LiveRegionProvider` supplies the implementation; every screen-reader announcement in the app
 * goes through `useAnnouncer`, never through ad-hoc `aria-live` nodes.
 */
export type Politeness = 'polite' | 'assertive';

export interface AnnounceOptions {
  /** Region to write to. Defaults to `'polite'`; `'assertive'` only for task-blocking errors. */
  politeness?: Politeness;
  /** Milliseconds before the region is emptied. Defaults to 7000; `0` keeps the message. */
  clearAfterMs?: number;
  /**
   * `'replace'` (default): the last message wins over one still pending in the same region.
   * `'append'`: a message still pending in the region is kept and this one is added after it.
   * `RouteAnnouncer` uses `'append'` so "Cita creada ..." announced right before a redirect is
   * not lost to "Navegaste a ...", and both are read in that order.
   */
  mode?: 'replace' | 'append';
}

export interface Announcer {
  announce: (message: string, options?: AnnounceOptions) => void;
  /** Empties one region, or both when no politeness is given. */
  clear: (politeness?: Politeness) => void;
}

export const AnnouncerContext = createContext<Announcer | null>(null);

/** Returns the app-wide announcer. Throws when rendered outside `LiveRegionProvider`. */
export function useAnnouncer(): Announcer {
  const announcer = useContext(AnnouncerContext);
  if (announcer === null) {
    throw new Error(
      'useAnnouncer debe usarse dentro de <LiveRegionProvider>. Monta el provider en la raíz de la app.',
    );
  }
  return announcer;
}
