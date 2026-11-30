import type { Politeness } from './useAnnouncer.ts';

/**
 * Texts and timings of the live-region system. Code and tests both import from here so the
 * expected announcements are never duplicated (see docs/03, "Convenciones").
 */

export const APP_NAME = 'ClinicFlow';

/** Region used when `announce` gets no `politeness`. */
export const DEFAULT_POLITENESS: Politeness = 'polite';

/** Delay between emptying a region and writing the message, so repeated texts are re-read. */
export const ANNOUNCE_WRITE_DELAY_MS = 50;

/** Time a written message stays in its region before it is emptied. */
export const DEFAULT_CLEAR_AFTER_MS = 7000;

/** Minimum loading time before `useLoadingAnnouncement` announces the loading message. */
export const DEFAULT_LOADING_DELAY_MS = 400;

/**
 * Joins a message still pending in a region with a new one (`mode: 'append'`), adding a period
 * to the first one when it has no sentence ending, so both read as separate sentences.
 */
export function joinAnnouncements(first: string, second: string): string {
  const trimmed = first.trimEnd();
  const separator = /[.!?…:]$/u.test(trimmed) ? ' ' : '. ';
  return `${trimmed}${separator}${second.trimStart()}`;
}

/** Polite announcement made by `RouteAnnouncer` after a pathname change. */
export function navigatedTo(title: string): string {
  return `Navegaste a ${title}`;
}

/** Value of `document.title` for a route with the given title. */
export function documentTitle(title: string): string {
  return `${title} | ${APP_NAME}`;
}
