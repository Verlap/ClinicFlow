import { QueryClient } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactElement } from 'react';
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router';
import { AppProviders } from '../app/providers.tsx';
import { routes } from '../app/router.tsx';
// Pages are lazy in the route table. Loading their modules up front keeps the first `import()`
// of each test file from eating into the timeout of its first `findBy*` query.
import '../modules/appointments/pages/AppointmentDetailPage.tsx';
import '../modules/appointments/pages/AppointmentsListPage.tsx';
import '../modules/appointments/pages/NewAppointmentPage.tsx';
import '../modules/providers/pages/NewProviderPage.tsx';
import '../modules/providers/pages/ProvidersListPage.tsx';

/** A fresh client per test: isolated cache and no retries, so errors surface immediately. */
export function createTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

/** Renders the app providers around a custom route table at `route`. */
export function renderRoutes(routeObjects: RouteObject[], route: string) {
  const queryClient = createTestQueryClient();
  const router = createMemoryRouter(routeObjects, { initialEntries: [route] });
  const user = userEvent.setup();
  const result = render(
    <AppProviders queryClient={queryClient}>
      <RouterProvider router={router} />
    </AppProviders>,
  );
  return { ...result, user, router, queryClient };
}

interface RenderOptions {
  /** Initial URL of the in-memory router. Defaults to `/`. */
  route?: string;
  /** Route pattern `ui` is mounted on, so it can read params (e.g. `/appointments/:id`). */
  path?: string;
}

/** Renders a single component inside the app providers and an in-memory router. */
export function renderWithProviders(
  ui: ReactElement,
  { route = '/', path = '*' }: RenderOptions = {},
) {
  return renderRoutes([{ path, element: ui }], route);
}

/**
 * Renders the whole app (real route table and layout) at `route`. The page is lazy: wait for its
 * content (`findBy*`) before using it.
 */
export function renderApp(route = '/') {
  return renderRoutes(routes, route);
}

/** The polite and assertive live regions rendered by `LiveRegionProvider`. */
export function liveRegions() {
  return {
    polite: screen.getByTestId('live-region-polite'),
    assertive: screen.getByTestId('live-region-assertive'),
  };
}
