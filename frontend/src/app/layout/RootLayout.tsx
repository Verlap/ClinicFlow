import { NavLink, Outlet, useNavigation } from 'react-router';
import { MAIN_CONTENT_ID, RouteAnnouncer } from '../../shared/a11y/RouteAnnouncer.tsx';
import { useLoadingAnnouncement } from '../../shared/a11y/useLoadingAnnouncement.ts';
import { SlowServerNotice } from '../../shared/api/SlowServerNotice.tsx';
import { appointmentTitles } from '../../modules/appointments/messages.ts';
import { providerTitles } from '../../modules/providers/messages.ts';
import { layoutMessages, pageLoadMessages } from './messages.ts';

const navItems = [
  { to: '/appointments', label: appointmentTitles.list },
  { to: '/providers', label: providerTitles.list },
] as const;

function navLinkClassName({ isActive }: { isActive: boolean }): string {
  const base = 'rounded-md px-3 py-2 font-medium underline-offset-4 hover:underline';
  return isActive
    ? `${base} bg-teal-700 text-white`
    : `${base} text-slate-700 hover:bg-zinc-100 hover:text-slate-900`;
}

/**
 * App shell: skip link (first focusable element), header with the primary navigation, `<main>`
 * and footer landmarks. `NavLink` sets `aria-current="page"` on the active link, so the current
 * section is not conveyed by color alone. `RouteAnnouncer` handles navigation announcements and
 * focus; `SlowServerNotice` shows the cold-start notice of the free backend. While the code of the
 * next page downloads, `<main>` is busy and, if it takes long, dimmed and announced.
 */
export function RootLayout() {
  const isLoadingPage = useNavigation().state === 'loading';
  useLoadingAnnouncement(isLoadingPage, { loadingMessage: pageLoadMessages.loading });

  return (
    <div className="flex min-h-screen flex-col bg-zinc-50">
      <a
        href={`#${MAIN_CONTENT_ID}`}
        className="sr-only rounded-md bg-teal-700 px-4 py-2 font-medium text-white focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-10"
      >
        {layoutMessages.skipLink}
      </a>

      <header className="border-b border-zinc-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-4 py-3">
          <p className="text-xl font-bold text-slate-900">{layoutMessages.appName}</p>
          <nav aria-label={layoutMessages.primaryNav}>
            <ul className="flex gap-2">
              {navItems.map((item) => (
                <li key={item.to}>
                  <NavLink to={item.to} className={navLinkClassName}>
                    {item.label}
                  </NavLink>
                </li>
              ))}
            </ul>
          </nav>
        </div>
        {/* Static text, always present: it is not an announcement, so no live region. */}
        <p className="border-t border-amber-300 bg-amber-50 text-amber-950">
          <span className="mx-auto block max-w-6xl px-4 py-2 text-sm font-medium">
            {layoutMessages.demoNotice}
          </span>
        </p>
      </header>

      <main
        id={MAIN_CONTENT_ID}
        tabIndex={-1}
        aria-busy={isLoadingPage}
        className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 aria-busy:opacity-60 aria-busy:transition-opacity aria-busy:delay-400"
      >
        <div className="mb-6 empty:hidden">
          <SlowServerNotice />
        </div>
        <Outlet />
      </main>

      <footer className="border-t border-zinc-200">
        <p className="mx-auto max-w-6xl px-4 py-4 text-sm text-slate-600">
          {layoutMessages.footer}
        </p>
      </footer>

      <RouteAnnouncer />
    </div>
  );
}
