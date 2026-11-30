import type { ReactNode } from 'react';
import { PAGE_TITLE_ID } from '../a11y/RouteAnnouncer.tsx';

/**
 * The single `<h1>` of a page. `tabIndex={-1}` lets `RouteAnnouncer` focus it programmatically
 * after a navigation without adding it to the Tab order.
 */
export function PageTitle({ children }: { children: ReactNode }) {
  return (
    <h1
      id={PAGE_TITLE_ID}
      tabIndex={-1}
      className="text-3xl font-bold tracking-tight text-slate-900"
    >
      {children}
    </h1>
  );
}
