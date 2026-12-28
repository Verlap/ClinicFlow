import { screen, waitFor, within } from '@testing-library/react';
import { delay, http, HttpResponse } from 'msw';
import { describe, expect, it } from 'vitest';
import { axe } from 'vitest-axe';
import { errorMessages } from '../../../shared/api/errorMessages.ts';
import { db, ids, makeAppointment } from '../../../test/msw/db.ts';
import { apiUrl } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { liveRegions, renderWithProviders } from '../../../test/render.tsx';
import { agendaMessages, filterMessages, tableMessages } from '../agendaMessages.ts';
import { appointmentTitles, statusLabels } from '../messages.ts';
import { AppointmentsListPage } from '../pages/AppointmentsListPage.tsx';

function renderList(route = '/appointments') {
  return renderWithProviders(<AppointmentsListPage />, { route, path: '/appointments' });
}

async function findTable() {
  return screen.findByRole('table', { name: /^Citas/ });
}

function dataRows(table: HTMLElement) {
  // The first row holds the column headers.
  return within(table).getAllByRole('row').slice(1);
}

function resultsRegion() {
  return screen.getByRole('region', { name: agendaMessages.resultsLabel });
}

/** Adds `count` scheduled appointments of Laura, one per half hour from 7 Dec 2026 08:00. */
function seedAppointments(count: number) {
  for (let index = 0; index < count; index += 1) {
    const start = Date.UTC(2026, 11, 7, 13) + index * 30 * 60_000;
    db.appointments.push(
      makeAppointment({
        id: `00000000-0000-4000-9000-${String(index).padStart(12, '0')}`,
        patient_name: `Paciente ${String(index + 1)}`,
        starts_at: new Date(start).toISOString(),
        ends_at: new Date(start + 30 * 60_000).toISOString(),
      }),
    );
  }
}

describe('AppointmentsListPage', () => {
  it('lists the appointments with times in the provider zone and unique row links', async () => {
    const { container } = renderList();

    expect(
      screen.getByRole('heading', { level: 1, name: appointmentTitles.list }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: agendaMessages.newAppointment })).toHaveAttribute(
      'href',
      '/appointments/new',
    );

    const table = await findTable();
    expect(table).toHaveAccessibleName(tableMessages.caption(3));
    for (const column of Object.values(tableMessages.columns)) {
      expect(within(table).getByRole('columnheader', { name: column })).toHaveAttribute(
        'scope',
        'col',
      );
    }
    const rows = dataRows(table);
    expect(rows).toHaveLength(3);
    // 15:00 UTC is 10:00 in Bogotá.
    const firstRow = within(rows[0] ?? table);
    expect(firstRow.getByText('miércoles 2 de diciembre a las 10:00')).toBeInTheDocument();
    expect(firstRow.getByText('Ana Pérez')).toBeInTheDocument();
    expect(await firstRow.findByText('Laura Gómez')).toBeInTheDocument();
    expect(firstRow.getByText(statusLabels.scheduled)).toBeInTheDocument();

    expect(
      screen.getByRole('link', {
        name: tableMessages.viewLinkLabel('Ana Pérez', 'miércoles 2 de diciembre a las 10:00'),
      }),
    ).toHaveAttribute('href', `/appointments/${ids.anaAppointment}`);
    expect(
      screen.getByRole('link', {
        name: tableMessages.viewLinkLabel('Carlos Díaz', 'jueves 3 de diciembre a las 09:00'),
      }),
    ).toBeInTheDocument();

    // The count is not announced on the first load: RouteAnnouncer already reads the page.
    await new Promise((resolve) => setTimeout(resolve, 100));
    expect(liveRegions().polite).not.toHaveTextContent(agendaMessages.resultCount(3));

    expect(await axe(container)).toHaveNoViolations();
  });

  it('marks the results busy while loading and announces slow loads', async () => {
    server.use(
      http.get(apiUrl('/appointments'), async () => {
        await delay(600);
      }),
    );
    renderList();

    expect(await screen.findByText(agendaMessages.loading)).toBeInTheDocument();
    expect(resultsRegion()).toHaveAttribute('aria-busy', 'true');
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(agendaMessages.loading);
    });

    await findTable();
    expect(resultsRegion()).toHaveAttribute('aria-busy', 'false');
  });

  it('filters by status, keeps the filter in the URL and announces the count', async () => {
    const { user, router } = renderList();
    await findTable();

    await user.selectOptions(
      screen.getByRole('combobox', { name: filterMessages.status }),
      statusLabels.confirmed,
    );
    await user.click(screen.getByRole('button', { name: filterMessages.submit }));

    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(agendaMessages.resultCount(1));
    });
    expect(router.state.location.search).toBe('?status=confirmed');
    const rows = dataRows(await findTable());
    expect(rows).toHaveLength(1);
    expect(within(rows[0] ?? document.body).getByText('Carlos Díaz')).toBeInTheDocument();
    // Focus stays on the button the user pressed.
    expect(screen.getByRole('button', { name: filterMessages.submit })).toHaveFocus();
  });

  it('initialises the form from the URL and treats "Hasta" as inclusive', async () => {
    renderList(`/appointments?provider=${ids.andres}&from=2026-12-03&to=2026-12-03`);

    const rows = dataRows(await findTable());
    expect(rows).toHaveLength(1);
    expect(within(rows[0] ?? document.body).getByText('Carlos Díaz')).toBeInTheDocument();
    expect(screen.getByLabelText(filterMessages.from)).toHaveValue('2026-12-03');
    expect(screen.getByLabelText(filterMessages.to)).toHaveValue('2026-12-03');
    expect(await screen.findByRole('option', { name: 'Andrés Rojas' })).toBeInTheDocument();
    expect(screen.getByRole('combobox', { name: filterMessages.provider })).toHaveValue(ids.andres);
  });

  it('clears the filters and announces when nothing matches', async () => {
    const { user, router } = renderList('/appointments?status=no_show');

    expect(await screen.findByText(agendaMessages.empty)).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: filterMessages.clear }));

    expect(dataRows(await findTable())).toHaveLength(3);
    expect(router.state.location.search).toBe('');
    expect(screen.getByRole('combobox', { name: filterMessages.status })).toHaveValue('');
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(agendaMessages.resultCount(3));
    });
  });

  it('rejects a date range that ends before it starts', async () => {
    const { user, router } = renderList();
    await findTable();

    await user.type(screen.getByLabelText(filterMessages.from), '2026-12-10');
    await user.type(screen.getByLabelText(filterMessages.to), '2026-12-01');
    await user.click(screen.getByRole('button', { name: filterMessages.submit }));

    const to = screen.getByLabelText(filterMessages.to);
    expect(to).toHaveAttribute('aria-invalid', 'true');
    expect(to).toHaveAccessibleDescription(filterMessages.invalidRange);
    expect(to).toHaveFocus();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.formErrors(1));
    });
    expect(router.state.location.search).toBe('');
  });

  it('paginates and keeps the filters in the URL', async () => {
    seedAppointments(25);
    const { user, router } = renderList('/appointments?status=scheduled');

    const table = await findTable();
    expect(table).toHaveAccessibleName(tableMessages.caption(26));
    expect(dataRows(table)).toHaveLength(20);
    const pagination = screen.getByRole('navigation', { name: agendaMessages.pagination });
    expect(within(pagination).getByText('Página 1 de 2')).toBeInTheDocument();

    await user.click(within(pagination).getByRole('button', { name: 'Página siguiente' }));

    await waitFor(() => {
      expect(within(pagination).getByText('Página 2 de 2')).toBeInTheDocument();
    });
    await waitFor(() => {
      expect(dataRows(screen.getByRole('table'))).toHaveLength(6);
    });
    expect(router.state.location.search).toBe('?status=scheduled&page=2');
    expect(screen.getByRole('combobox', { name: filterMessages.status })).toHaveValue('scheduled');
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(agendaMessages.resultCount(26));
    });
  });

  it('sorts every page by the chosen column, with numbers by value', async () => {
    db.appointments = [];
    seedAppointments(25);
    const { user, router, container } = renderList('/appointments?status=scheduled&page=2');
    await findTable();
    const header = (name: string) => screen.getByRole('columnheader', { name });
    const patients = () =>
      dataRows(screen.getByRole('table')).map(
        (tableRow) => within(tableRow).getAllByRole('cell')[1]?.textContent,
      );
    const numbered = (numbers: number[]) => numbers.map((number) => `Paciente ${String(number)}`);
    expect(header('Fecha y hora')).toHaveAttribute('aria-sort', 'ascending');
    expect(header('Paciente')).not.toHaveAttribute('aria-sort');

    await user.click(screen.getByRole('button', { name: 'Paciente' }));

    // Back to page 1, keeping the filter: 1, 2, 3 ... 20, not 1, 10, 11 ... 2.
    expect(router.state.location.search).toBe('?status=scheduled&sort=patient_name');
    await waitFor(() => {
      expect(patients()).toEqual(numbered(Array.from({ length: 20 }, (_, index) => index + 1)));
    });
    expect(header('Paciente')).toHaveAttribute('aria-sort', 'ascending');
    expect(header('Fecha y hora')).not.toHaveAttribute('aria-sort');
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent('Ordenado por Paciente, ascendente');
    });

    await user.click(screen.getByRole('button', { name: 'Paciente' }));

    expect(router.state.location.search).toBe('?status=scheduled&sort=patient_name&dir=desc');
    await waitFor(() => {
      // Numbers that only exist on page 2 in ascending order: the API sorts, not the page.
      expect(patients().slice(0, 3)).toEqual(numbered([25, 24, 23]));
    });
    expect(header('Paciente')).toHaveAttribute('aria-sort', 'descending');
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent('Ordenado por Paciente, descendente');
    });
    expect(screen.getByRole('button', { name: 'Paciente' })).toHaveFocus();
    expect(await axe(container)).toHaveNoViolations();
  });

  it('keeps the sort when filtering and ignores an unknown column in the URL', async () => {
    const { user, router } = renderList('/appointments?sort=provider_name&dir=desc');
    await findTable();

    await user.selectOptions(
      screen.getByRole('combobox', { name: filterMessages.status }),
      statusLabels.confirmed,
    );
    await user.click(screen.getByRole('button', { name: filterMessages.submit }));
    expect(router.state.location.search).toBe('?status=confirmed&sort=provider_name&dir=desc');

    await router.navigate('/appointments?sort=reason');
    await waitFor(() => {
      expect(screen.getByRole('columnheader', { name: 'Fecha y hora' })).toHaveAttribute(
        'aria-sort',
        'ascending',
      );
    });
  });

  it('only offers sorting on columns with data', async () => {
    renderList();
    const actions = within(await findTable()).getByRole('columnheader', { name: 'Acciones' });
    expect(within(actions).queryByRole('button')).not.toBeInTheDocument();
  });

  it('announces a network failure and recovers with "Reintentar"', async () => {
    server.use(http.get(apiUrl('/appointments'), () => HttpResponse.error()));
    const { user } = renderList();

    const retry = await screen.findByRole('button', { name: agendaMessages.retry });
    expect(within(resultsRegion()).getByText(errorMessages.server)).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.server);
    });

    server.resetHandlers();
    await user.click(retry);

    expect(dataRows(await findTable())).toHaveLength(3);
    expect(within(resultsRegion()).queryByText(errorMessages.server)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(agendaMessages.resultCount(3));
    });
  });
});
