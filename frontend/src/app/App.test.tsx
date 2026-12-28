import { render, screen, waitFor } from '@testing-library/react';
import type { RouteObject } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import { axe } from 'vitest-axe';
import { appointmentTitles } from '../modules/appointments/messages.ts';
import { providerTitles } from '../modules/providers/messages.ts';
import { navigatedTo } from '../shared/a11y/messages.ts';
import { liveRegions, renderApp, renderRoutes } from '../test/render.tsx';
import { App } from './App.tsx';
import { layoutMessages, notFoundMessages, pageLoadMessages } from './layout/messages.ts';
import { routes } from './router.tsx';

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

/** The real route table with the page at `path` loaded by `lazy` instead. */
function routesWithLazyPage(path: string, lazy: () => Promise<{ Component: () => null }>) {
  const replace = (route: RouteObject): RouteObject => {
    if (route.path === path) return { path, handle: route.handle as unknown, lazy };
    if (route.children === undefined) return route;
    return { ...route, children: route.children.map(replace) };
  };
  return routes.map(replace);
}

describe('page loading', () => {
  it('shows a loading state while the first page downloads', async () => {
    renderApp('/appointments');

    expect(screen.getByRole('main')).toHaveAttribute('aria-busy', 'true');
    expect(screen.getByText(pageLoadMessages.loading)).toBeInTheDocument();

    await screen.findByRole('heading', { level: 1, name: appointmentTitles.list });
    expect(screen.getByRole('main')).toHaveAttribute('aria-busy', 'false');
  });

  it('keeps the current page, marked busy and announced, while the next one downloads', async () => {
    const pending = new Promise<{ Component: () => null }>(() => undefined);
    const { user } = renderRoutes(
      routesWithLazyPage('providers', () => pending),
      '/appointments',
    );
    await screen.findByRole('heading', { level: 1, name: appointmentTitles.list });

    await user.click(screen.getByRole('link', { name: providerTitles.list }));

    expect(screen.getByRole('main')).toHaveAttribute('aria-busy', 'true');
    expect(
      screen.getByRole('heading', { level: 1, name: appointmentTitles.list }),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(liveRegions().polite).toHaveTextContent(pageLoadMessages.loading);
    });
  });

  it('offers a reload inside the layout when a page cannot be downloaded', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const { user, container } = renderRoutes(
      routesWithLazyPage('providers', () => Promise.reject(new TypeError('Failed to fetch'))),
      '/appointments',
    );
    await screen.findByRole('heading', { level: 1, name: appointmentTitles.list });

    await user.click(screen.getByRole('link', { name: providerTitles.list }));

    const heading = await screen.findByRole('heading', {
      level: 1,
      name: pageLoadMessages.errorTitle,
    });
    expect(screen.getByRole('button', { name: pageLoadMessages.reload })).toBeInTheDocument();
    expect(screen.getByRole('navigation', { name: layoutMessages.primaryNav })).toBeInTheDocument();
    await waitFor(() => {
      expect(heading).toHaveFocus();
      expect(liveRegions().assertive).toHaveTextContent(pageLoadMessages.errorTitle);
    });
    expect(await axe(container)).toHaveNoViolations();
  });
});
