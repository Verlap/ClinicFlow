import { act, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Link, Outlet, RouterProvider, createMemoryRouter, useNavigate } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { LiveRegionProvider } from '../LiveRegionProvider.tsx';
import { RouteAnnouncer } from '../RouteAnnouncer.tsx';
import {
  ANNOUNCE_WRITE_DELAY_MS,
  documentTitle,
  joinAnnouncements,
  navigatedTo,
} from '../messages.ts';
import type { RouteHandle } from '../routeHandle.ts';
import { useAnnouncer } from '../useAnnouncer.ts';

const CREATED = 'Cita creada para Ana Pérez el martes 2 de diciembre a las 10:00';

function Layout() {
  return (
    <>
      <RouteAnnouncer />
      <nav aria-label="Principal">
        <Link to="/">Inicio</Link>
        <Link to="/appointments">Citas</Link>
        <Link to="/appointments?page=2">Página 2 de citas</Link>
        <Link to="/no-heading">Sin encabezado</Link>
      </nav>
      <main id="main-content" tabIndex={-1}>
        <Outlet />
      </main>
    </>
  );
}

function PageTitle({ children }: { children: string }) {
  return (
    <h1 id="page-title" tabIndex={-1}>
      {children}
    </h1>
  );
}

function NewAppointmentPage() {
  const { announce } = useAnnouncer();
  const navigate = useNavigate();

  return (
    <>
      <PageTitle>Nueva cita</PageTitle>
      <button
        type="button"
        onClick={() => {
          announce(CREATED);
          void navigate('/appointments/1');
        }}
      >
        Agendar cita
      </button>
    </>
  );
}

const homeHandle: RouteHandle = { title: 'Inicio' };
const appointmentsHandle: RouteHandle = { title: 'Citas' };
const newAppointmentHandle: RouteHandle = { title: 'Nueva cita' };
const detailHandle: RouteHandle = { title: 'Detalle de cita' };
const noHeadingHandle: RouteHandle = { title: 'Sin encabezado' };

function renderApp(initialPath = '/') {
  const router = createMemoryRouter(
    [
      {
        path: '/',
        element: <Layout />,
        handle: { title: 'Raíz' } satisfies RouteHandle,
        children: [
          { index: true, element: <PageTitle>Inicio</PageTitle>, handle: homeHandle },
          {
            path: 'appointments',
            handle: appointmentsHandle,
            children: [
              // No handle here: the title comes from the deepest match that declares one.
              { index: true, element: <PageTitle>Citas</PageTitle> },
              { path: 'new', element: <NewAppointmentPage />, handle: newAppointmentHandle },
              {
                path: ':id',
                element: <PageTitle>Detalle de cita</PageTitle>,
                handle: detailHandle,
              },
            ],
          },
          { path: 'no-heading', element: <p>Contenido sin título</p>, handle: noHeadingHandle },
        ],
      },
    ],
    { initialEntries: [initialPath] },
  );

  return render(
    <LiveRegionProvider>
      <RouterProvider router={router} />
    </LiveRegionProvider>,
  );
}

function politeRegion(): HTMLElement {
  return screen.getByTestId('live-region-polite');
}

async function flushAnnouncements(): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ANNOUNCE_WRITE_DELAY_MS);
  });
}

describe('RouteAnnouncer', () => {
  beforeEach(() => {
    // Testing Library's async wrapper (used by user-event) waits on a setTimeout(0) and only
    // auto-advances Jest fake timers, so Vitest's clock must also follow real time here.
    vi.useFakeTimers({ shouldAdvanceTime: true });
    document.title = '';
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  function setupUser() {
    return userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
  }

  it('sets the document title on the first render without announcing or moving focus', async () => {
    renderApp();
    await flushAnnouncements();

    expect(screen.getByRole('heading', { level: 1, name: 'Inicio' })).toBeInTheDocument();
    expect(document.title).toBe(documentTitle('Inicio'));
    expect(politeRegion()).toBeEmptyDOMElement();
    expect(document.body).toHaveFocus();
  });

  it('announces the new page, updates the title and focuses the h1 on navigation', async () => {
    const user = setupUser();
    renderApp();

    await user.click(screen.getByRole('link', { name: 'Citas' }));
    await flushAnnouncements();

    const heading = screen.getByRole('heading', { level: 1, name: 'Citas' });
    expect(politeRegion()).toHaveTextContent(navigatedTo('Citas'));
    expect(document.title).toBe(documentTitle('Citas'));
    expect(heading).toHaveFocus();
  });

  it('moves focus to main when the page has no h1', async () => {
    const user = setupUser();
    renderApp();

    await user.click(screen.getByRole('link', { name: 'Sin encabezado' }));
    await flushAnnouncements();

    expect(screen.getByText('Contenido sin título')).toBeInTheDocument();
    expect(screen.getByRole('main')).toHaveFocus();
    expect(politeRegion()).toHaveTextContent(navigatedTo('Sin encabezado'));
    expect(document.title).toBe(documentTitle('Sin encabezado'));
  });

  it('does not announce nor move focus on query-string-only changes', async () => {
    const user = setupUser();
    renderApp('/appointments');
    await flushAnnouncements();

    const pageLink = screen.getByRole('link', { name: 'Página 2 de citas' });
    await user.click(pageLink);
    await flushAnnouncements();

    expect(politeRegion()).toBeEmptyDOMElement();
    expect(pageLink).toHaveFocus();
    expect(document.title).toBe(documentTitle('Citas'));
  });

  it('reads an action message before the navigation it triggers', async () => {
    const user = setupUser();
    renderApp('/appointments/new');

    await user.click(screen.getByRole('button', { name: 'Agendar cita' }));
    await flushAnnouncements();

    expect(screen.getByRole('heading', { level: 1, name: 'Detalle de cita' })).toHaveFocus();
    const text = politeRegion().textContent;
    expect(text).toBe(joinAnnouncements(CREATED, navigatedTo('Detalle de cita')));
    expect(text.indexOf(CREATED)).toBeLessThan(text.indexOf(navigatedTo('Detalle de cita')));
  });
});
