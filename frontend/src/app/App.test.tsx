import { render, screen, waitFor } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { axe } from 'vitest-axe';
import { appointmentTitles } from '../modules/appointments/messages.ts';
import { providerTitles } from '../modules/providers/messages.ts';
import { navigatedTo } from '../shared/a11y/messages.ts';
import { liveRegions, renderApp } from '../test/render.tsx';
import { App } from './App.tsx';
import { layoutMessages, notFoundMessages } from './layout/messages.ts';

describe('App', () => {
  it('redirects the root URL to the appointments agenda', async () => {
    render(<App />);

    expect(
      await screen.findByRole('heading', { level: 1, name: appointmentTitles.list }),
    ).toBeInTheDocument();
    expect(window.location.pathname).toBe('/appointments');
  });

  it('does not announce the initial redirect from the root URL as a navigation', async () => {
    renderApp('/');

    const heading = await screen.findByRole('heading', { level: 1, name: appointmentTitles.list });
    // Longer than the live region's write delay, so a pending announcement would be visible.
    await new Promise((resolve) => setTimeout(resolve, 100));

    // Only the navigation matters here: the agenda may announce a slow first load on its own.
    expect(liveRegions().polite).not.toHaveTextContent(navigatedTo(appointmentTitles.list));
    expect(heading).not.toHaveFocus();
    expect(document.title).toBe(`${appointmentTitles.list} | ClinicFlow`);
  });
});

describe('RootLayout', () => {
  it('renders the banner, primary navigation, main and footer landmarks', async () => {
    renderApp('/appointments');

    await screen.findByRole('heading', { level: 1, name: appointmentTitles.list });
    expect(screen.getByRole('banner')).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: layoutMessages.primaryNav })).toBeInTheDocument();
    expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content');
    expect(screen.getByRole('contentinfo')).toBeInTheDocument();
  });

  it.each(['/appointments/new', '/providers'])(
    'warns against entering real data on %s',
    async (route) => {
      renderApp(route);
      await screen.findByRole('heading', { level: 1 });

      expect(screen.getByRole('banner')).toHaveTextContent(layoutMessages.demoNotice);
    },
  );

  it('makes the skip link the first focusable element and points it at main', async () => {
    const { user } = renderApp('/appointments');
    await screen.findByRole('heading', { level: 1, name: appointmentTitles.list });

    await user.tab();

    const skipLink = screen.getByRole('link', { name: layoutMessages.skipLink });
    expect(skipLink).toHaveFocus();
    expect(skipLink).toHaveAttribute('href', '#main-content');
  });

  it('marks only the active navigation link with aria-current="page"', async () => {
    renderApp('/providers');
    await screen.findByRole('heading', { level: 1, name: providerTitles.list });

    const nav = screen.getByRole('navigation', { name: layoutMessages.primaryNav });
    expect(nav.querySelector('[aria-current="page"]')).toHaveTextContent(providerTitles.list);
    expect(screen.getByRole('link', { name: appointmentTitles.list })).not.toHaveAttribute(
      'aria-current',
    );
  });

  it('announces the navigation, updates the title and focuses the new heading', async () => {
    const { user } = renderApp('/appointments');
    await screen.findByRole('heading', { level: 1, name: appointmentTitles.list });

    await user.click(screen.getByRole('link', { name: providerTitles.list }));

    const heading = await screen.findByRole('heading', { level: 1, name: providerTitles.list });
    await waitFor(() => {
      expect(heading).toHaveFocus();
    });
    expect(document.title).toBe(`${providerTitles.list} | ClinicFlow`);
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(navigatedTo(providerTitles.list));
    });
  });

  it('shows the 404 page for unknown routes with a way back', async () => {
    renderApp('/no-existe');

    expect(
      await screen.findByRole('heading', { level: 1, name: notFoundMessages.title }),
    ).toBeInTheDocument();
    expect(screen.getByRole('link', { name: notFoundMessages.backToAgenda })).toHaveAttribute(
      'href',
      '/appointments',
    );
  });

  it.each(['/appointments', '/providers', '/no-existe'])(
    'has no detectable accessibility violations on %s',
    async (route) => {
      const { container } = renderApp(route);
      await screen.findByRole('heading', { level: 1 });

      expect(await axe(container)).toHaveNoViolations();
    },
  );
});
