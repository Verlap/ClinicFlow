import { QueryClient } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { ReactElement } from 'react';
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router';
import { AppProviders } from '../app/providers.tsx';
import { routes } from '../app/router.tsx';

/** A fresh client per test: isolated cache and no retries, so errors surface immediately. */
export function createTestQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  });
}

function renderRouter(routeObjects: RouteObject[], route: string) {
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
  return renderRouter([{ path, element: ui }], route);
}

/** Renders the whole app (real route table and layout) at `route`. */
export function renderApp(route = '/') {
  return renderRouter(routes, route);
}

/** The polite and assertive live regions rendered by `LiveRegionProvider`. */
export function liveRegions() {
  return {
    polite: screen.getByTestId('live-region-polite'),
    assertive: screen.getByTestId('live-region-assertive'),
  };
}
