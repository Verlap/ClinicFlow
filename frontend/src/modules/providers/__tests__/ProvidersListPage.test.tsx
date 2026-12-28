import { screen, waitFor, within } from '@testing-library/react';
import { delay, http } from 'msw';
import { describe, expect, it } from 'vitest';
import { axe } from 'vitest-axe';
import { errorMessages } from '../../../shared/api/errorMessages.ts';
import { db, FIXTURE_TIMEZONE } from '../../../test/msw/db.ts';
import { apiUrl, errorResponse } from '../../../test/msw/handlers.ts';
import { server } from '../../../test/msw/server.ts';
import { liveRegions, renderApp } from '../../../test/render.tsx';
import { providerListMessages as messages, providerTitles } from '../messages.ts';

function row(name: string): HTMLElement {
  const cell = screen.getByRole('cell', { name });
  const tableRow = cell.closest('tr');
  if (tableRow === null) throw new Error(`No row for ${name}`);
  return tableRow;
}

/** Adds `count` providers named "Profesional 01", "Profesional 02", ... to the fake backend. */
function addProviders(count: number, { isActive = true } = {}) {
  for (let index = 1; index <= count; index += 1) {
    const number = String(index).padStart(2, '0');
    db.providers.push({
      id: `00000000-0000-4000-9000-${String(isActive ? 0 : 1)}000000000${number}`,
      full_name: `${isActive ? 'Profesional' : 'Retirado'} ${number}`,
      specialty: 'Medicina general',
      timezone: FIXTURE_TIMEZONE,
      is_active: isActive,
      working_blocks: [],
      created_at: '2026-11-01T15:00:00Z',
    });
  }
}

describe('ProvidersListPage', () => {
  it('lists active providers with a readable schedule and links to the registration form', async () => {
    const { container } = renderApp('/providers');

    const table = await screen.findByRole('table', { name: messages.caption });
    expect(
      screen.getByRole('heading', { level: 1, name: providerTitles.list }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: messages.newProvider })).toHaveAttribute(
      'href',
      '/providers/new',
    );
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((header) => header.textContent),
    ).toEqual(['Nombre', 'Especialidad', 'Zona horaria', 'Horario', 'Estado']);

    // Active only by default.
    expect(screen.getByRole('cell', { name: 'Andrés Rojas' })).toBeInTheDocument();
    expect(screen.queryByRole('cell', { name: 'Marta Ruiz' })).not.toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: messages.includeInactive })).not.toBeChecked();

    const laura = row('Laura Gómez');
    expect(within(laura).getByRole('cell', { name: 'Medicina general' })).toBeInTheDocument();
    expect(within(laura).getByRole('cell', { name: FIXTURE_TIMEZONE })).toBeInTheDocument();
    const schedule = within(laura)
      .getAllByRole('listitem')
      .map((item) => item.textContent);
    expect(schedule).toEqual([
      'lunes 08:00–12:00 (30 min)',
      'martes 08:00–12:00 (30 min)',
      'miércoles 08:00–12:00 (30 min)',
      'jueves 08:00–12:00 (30 min)',
      'viernes 08:00–12:00 (30 min)',
    ]);
    expect(within(laura).getByText(messages.active)).toBeInTheDocument();

    // The initial load is not a user action: no result count is announced.
    expect(liveRegions().polite).not.toHaveTextContent(messages.found(2));
    expect(table.closest('[aria-busy]')).toHaveAttribute('aria-busy', 'false');
    expect(await axe(container)).toHaveNoViolations();
  });

  it('includes inactive providers on demand, keeps it in the URL and announces the count', async () => {
    const { user, router } = renderApp('/providers');
    await screen.findByRole('table', { name: messages.caption });

    await user.click(screen.getByRole('checkbox', { name: messages.includeInactive }));

    expect(router.state.location.search).toBe('?inactive=1');
    await screen.findByRole('table', { name: messages.captionWithInactive });
    const marta = row('Marta Ruiz');
    expect(within(marta).getByText(messages.inactive)).toBeInTheDocument();
    expect(within(marta).getByRole('cell', { name: messages.noSchedule })).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(messages.found(3));
    });

    await user.click(screen.getByRole('checkbox', { name: messages.includeInactive }));
    expect(router.state.location.search).toBe('');
    await waitFor(() => {
      expect(screen.queryByRole('cell', { name: 'Marta Ruiz' })).not.toBeInTheDocument();
    });
  });

  it('reads the filter from the URL', async () => {
    renderApp('/providers?inactive=1');

    expect(await screen.findByRole('cell', { name: 'Marta Ruiz' })).toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: messages.includeInactive })).toBeChecked();
  });

  it('marks the results busy while loading', async () => {
    server.use(
      http.get(apiUrl('/providers'), async () => {
        await delay(100);
        return errorResponse(500, 'internal_error');
      }),
    );
    renderApp('/providers');

    const loading = await screen.findByText(messages.loading);
    expect(loading.closest('[aria-busy]')).toHaveAttribute('aria-busy', 'true');
    const alertText = await screen.findByText(errorMessages.server);
    expect(alertText.closest('[aria-busy]')).toHaveAttribute('aria-busy', 'false');
  });

  it('paginates keeping the filter and resets the page when the filter changes', async () => {
    // 2 active fixtures + 1 inactive + 20 active + 5 inactive = 28 with inactive ones.
    addProviders(20);
    addProviders(5, { isActive: false });
    const { user, router } = renderApp('/providers?inactive=1');

    await screen.findByRole('cell', { name: 'Andrés Rojas' });
    const pagination = screen.getByRole('navigation', { name: messages.pagination });
    expect(within(pagination).getByText('Página 1 de 2')).toBeInTheDocument();

    await user.click(within(pagination).getByRole('button', { name: 'Página siguiente' }));

    const params = new URLSearchParams(router.state.location.search);
    expect(params.get('inactive')).toBe('1');
    expect(params.get('page')).toBe('2');
    // Sorted by name: page 2 holds the last 8 ("Retirado 01..05" sort after "Profesional").
    expect(await screen.findByRole('cell', { name: 'Retirado 05' })).toBeInTheDocument();
    expect(screen.queryByRole('cell', { name: 'Andrés Rojas' })).not.toBeInTheDocument();
    expect(screen.getByRole('checkbox', { name: messages.includeInactive })).toBeChecked();
    expect(screen.getByText('Página 2 de 2')).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(messages.found(28));
    });

    await user.click(screen.getByRole('checkbox', { name: messages.includeInactive }));
    expect(router.state.location.search).toBe('');
    expect(await screen.findByRole('cell', { name: 'Andrés Rojas' })).toBeInTheDocument();
    expect(screen.getByText('Página 1 de 2')).toBeInTheDocument();
  });

  it('sorts by the chosen column, keeps it in the URL and announces it', async () => {
    const { user, router, container } = renderApp('/providers?inactive=1');
    await screen.findByRole('cell', { name: 'Marta Ruiz' });
    const names = () =>
      screen
        .getAllByRole('row')
        .slice(1)
        .map((tableRow) => within(tableRow).getAllByRole('cell')[0]?.textContent);
    const header = (name: string) => screen.getByRole('columnheader', { name });
    expect(header('Nombre')).toHaveAttribute('aria-sort', 'ascending');

    await user.click(screen.getByRole('button', { name: 'Especialidad' }));

    expect(router.state.location.search).toBe('?inactive=1&sort=specialty');
    await waitFor(() => {
      expect(names()).toEqual(['Marta Ruiz', 'Laura Gómez', 'Andrés Rojas']);
    });
    expect(header('Especialidad')).toHaveAttribute('aria-sort', 'ascending');
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent('Ordenado por Especialidad, ascendente');
    });

    // Already cached: no loading, but the order is still announced.
    await user.click(screen.getByRole('button', { name: 'Nombre' }));
    expect(router.state.location.search).toBe('?inactive=1');
    expect(names()).toEqual(['Andrés Rojas', 'Laura Gómez', 'Marta Ruiz']);
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent('Ordenado por Nombre, ascendente');
    });
    expect(await axe(container)).toHaveNoViolations();
  });

  it('shows an empty state', async () => {
    db.providers = [];
    renderApp('/providers');

    expect(await screen.findByText(messages.empty)).toBeInTheDocument();
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });

  it('announces a failure assertively and recovers with "Reintentar"', async () => {
    server.use(
      http.get(apiUrl('/providers'), () => errorResponse(500, 'internal_error'), { once: true }),
    );
    const { user, container } = renderApp('/providers');

    expect(await screen.findByText(messages.loadErrorTitle)).toBeInTheDocument();
    expect(screen.getByText(errorMessages.server)).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().assertive).toHaveTextContent(errorMessages.server);
    });
    // The visual alert is not a live region: the LiveRegion system makes the announcement.
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(await axe(container)).toHaveNoViolations();

    await user.click(screen.getByRole('button', { name: messages.retry }));

    expect(await screen.findByRole('table', { name: messages.caption })).toBeInTheDocument();
    expect(screen.queryByText(messages.loadErrorTitle)).not.toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(messages.found(2));
    });
  });
});
