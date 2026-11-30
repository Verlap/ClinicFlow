import { createBrowserRouter, redirect, type RouteObject } from 'react-router';
import { AppointmentDetailPage } from '../modules/appointments/pages/AppointmentDetailPage.tsx';
import { AppointmentsListPage } from '../modules/appointments/pages/AppointmentsListPage.tsx';
import { NewAppointmentPage } from '../modules/appointments/pages/NewAppointmentPage.tsx';
import { NewProviderPage } from '../modules/providers/pages/NewProviderPage.tsx';
import { ProvidersListPage } from '../modules/providers/pages/ProvidersListPage.tsx';
import type { RouteHandle } from '../shared/a11y/routeHandle.ts';
import { RootLayout } from './layout/RootLayout.tsx';
import { NotFoundPage } from './layout/NotFoundPage.tsx';
import { appointmentTitles } from '../modules/appointments/messages.ts';
import { providerTitles } from '../modules/providers/messages.ts';
import { notFoundMessages } from './layout/messages.ts';

function handle(title: string): RouteHandle {
  return { title };
}

/**
 * Route table of the app (docs/03, "Rutas"). Every route declares `handle.title`, which
 * `RouteAnnouncer` uses for `document.title` and the navigation announcement.
 */
export const routes: RouteObject[] = [
  {
    path: '/',
    element: <RootLayout />,
    children: [
      // A loader redirect resolves before the first render, so loading `/` is not announced as a
      // navigation and does not move focus (an element-level <Navigate> would do both).
      { index: true, loader: () => redirect('/appointments') },
      {
        path: 'appointments',
        element: <AppointmentsListPage />,
        handle: handle(appointmentTitles.list),
      },
      {
        path: 'appointments/new',
        element: <NewAppointmentPage />,
        handle: handle(appointmentTitles.create),
      },
      {
        path: 'appointments/:appointmentId',
        element: <AppointmentDetailPage />,
        handle: handle(appointmentTitles.detail),
      },
      {
        path: 'providers',
        element: <ProvidersListPage />,
        handle: handle(providerTitles.list),
      },
      {
        path: 'providers/new',
        element: <NewProviderPage />,
        handle: handle(providerTitles.create),
      },
      { path: '*', element: <NotFoundPage />, handle: handle(notFoundMessages.title) },
    ],
  },
];

export function createAppRouter() {
  return createBrowserRouter(routes);
}
