import { useEffect, useRef } from 'react';
import { useLocation, useMatches, type UIMatch } from 'react-router';
import { APP_NAME, documentTitle, navigatedTo } from './messages.ts';
import { isRouteHandle } from './routeHandle.ts';
import { useAnnouncer } from './useAnnouncer.ts';

/** Id of the `<h1>` of every page (rendered with `tabIndex={-1}`). */
export const PAGE_TITLE_ID = 'page-title';
/** Id of the `<main>` landmark (rendered with `tabIndex={-1}`), the focus fallback. */
export const MAIN_CONTENT_ID = 'main-content';

/** `handle.title` of the deepest matched route that declares one. */
function findRouteTitle(matches: readonly UIMatch[]): string | undefined {
  for (let index = matches.length - 1; index >= 0; index -= 1) {
    const handle = matches[index]?.handle;
    if (isRouteHandle(handle)) {
      return handle.title;
    }
  }
  return undefined;
}

function focusPageStart(): void {
  const target =
    document.getElementById(PAGE_TITLE_ID) ??
    document.getElementById(MAIN_CONTENT_ID) ??
    document.querySelector('main');
  target?.focus();
}

/**
 * Scenario 1 of the live-region system (docs/03). Rendered once inside the router layout: keeps
 * `document.title` in sync with the active route and, on every pathname change (never on the
 * first render nor on query-string-only changes), announces the new page and moves focus to its
 * heading.
 */
export function RouteAnnouncer() {
  const { pathname } = useLocation();
  const title = findRouteTitle(useMatches());
  const { announce } = useAnnouncer();
  const previousPathname = useRef<string | null>(null);

  useEffect(() => {
    document.title = title === undefined ? APP_NAME : documentTitle(title);

    const isFirstRender = previousPathname.current === null;
    const pathnameChanged = previousPathname.current !== pathname;
    previousPathname.current = pathname;
    if (isFirstRender || !pathnameChanged) {
      return;
    }

    if (title !== undefined) {
      // 'append' keeps an action message announced right before a redirect ("Cita creada ...")
      // and reads the navigation after it.
      announce(navigatedTo(title), { mode: 'append' });
    }
    // Effects run after commit, so the new page heading is already in the DOM.
    focusPageStart();
  }, [pathname, title, announce]);

  return null;
}
