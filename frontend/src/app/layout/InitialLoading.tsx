import { MAIN_CONTENT_ID } from '../../shared/a11y/RouteAnnouncer.tsx';
import { useLoadingAnnouncement } from '../../shared/a11y/useLoadingAnnouncement.ts';
import { Spinner } from '../../shared/ui/Spinner.tsx';
import { pageLoadMessages } from './messages.ts';

/** Shown on the first visit while the code of the initial page downloads. */
export function InitialLoading() {
  useLoadingAnnouncement(true, { loadingMessage: pageLoadMessages.loading });

  return (
    <main
      id={MAIN_CONTENT_ID}
      tabIndex={-1}
      aria-busy="true"
      className="mx-auto w-full max-w-6xl px-4 py-8"
    >
      <Spinner label={pageLoadMessages.loading} />
    </main>
  );
}
