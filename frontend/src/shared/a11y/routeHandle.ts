/**
 * Shape of `handle` on every route of the router. `RouteAnnouncer` reads `title` from the
 * deepest matched route to set `document.title` and to announce the navigation.
 */
export interface RouteHandle {
  title: string;
}

export function isRouteHandle(handle: unknown): handle is RouteHandle {
  return (
    typeof handle === 'object' &&
    handle !== null &&
    'title' in handle &&
    typeof handle.title === 'string'
  );
}
