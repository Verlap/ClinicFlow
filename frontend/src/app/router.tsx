import { createBrowserRouter, redirect, type RouteObject } from 'react-router';
import type { RouteHandle } from '../shared/a11y/routeHandle.ts';
import { InitialLoading } from './layout/InitialLoading.tsx';
import { NotFoundPage } from './layout/NotFoundPage.tsx';
import { PageErrorBoundary } from './layout/PageErrorBoundary.tsx';
import { RootLayout } from './layout/RootLayout.tsx';
import { appointmentTitles } from '../modules/appointments/messages.ts';
import { providerTitles } from '../modules/providers/messages.ts';
import { notFoundMessages } from './layout/messages.ts';

function handle(title: string): RouteHandle {
  return { title };
}

/**
 * Route table of the app (docs/03, "Rutas"). Every route declares `handle.title`, which
 * `RouteAnnouncer` uses for `document.title` and the navigation announcement.
 *
 * Pages are loaded with the route's `lazy`, not `React.lazy`: the router waits for the page's
 * code before changing the location, so its heading is already in the DOM when `RouteAnnouncer`
 * moves focus to it.
 */
export const routes: RouteObject[] = [
  {
    path: '/',
    element: <RootLayout />,
    HydrateFallback: InitialLoading,
    children: [
      {
        // Pathless: a page that fails keeps the layout and its navigation around the error.
        ErrorBoundary: PageErrorBoundary,
        children: [
          // A loader redirect resolves before the first render, so loading `/` is not announced as a
          // navigation and does not move focus (an element-level <Navigate> would do both).
          { index: true, loader: () => redirect('/appointments') },
          {
            path: 'appointments',
            lazy: async () => {
              const { AppointmentsListPage } =
                await import('../modules/appointments/pages/AppointmentsListPage.tsx');
              return { Component: AppointmentsListPage };
            },
            handle: handle(appointmentTitles.list),
          },
          {
            path: 'appointments/new',
            lazy: async () => {
              const { NewAppointmentPage } =
                await import('../modules/appointments/pages/NewAppointmentPage.tsx');
              return { Component: NewAppointmentPage };
            },
            handle: handle(appointmentTitles.create),
          },
          {
            path: 'appointments/:appointmentId',
            lazy: async () => {
              const { AppointmentDetailPage } =
                await import('../modules/appointments/pages/AppointmentDetailPage.tsx');
              return { Component: AppointmentDetailPage };
            },
            handle: handle(appointmentTitles.detail),
          },
          {
            path: 'providers',
            lazy: async () => {
              const { ProvidersListPage } =
                await import('../modules/providers/pages/ProvidersListPage.tsx');
              return { Component: ProvidersListPage };
            },
            handle: handle(providerTitles.list),
          },
          {
            path: 'providers/new',
            lazy: async () => {
              const { NewProviderPage } =
                await import('../modules/providers/pages/NewProviderPage.tsx');
              return { Component: NewProviderPage };
            },
            handle: handle(providerTitles.create),
          },
          { path: '*', element: <NotFoundPage />, handle: handle(notFoundMessages.title) },
        ],
      },
    ],
  },
];

export function createAppRouter() {
  return createBrowserRouter(routes);
}
