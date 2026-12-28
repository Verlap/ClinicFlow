import { useEffect } from 'react';
import { useAnnouncer } from '../../shared/a11y/useAnnouncer.ts';
import { Button } from '../../shared/ui/Button.tsx';
import { PageTitle } from '../../shared/ui/PageTitle.tsx';
import { pageLoadMessages } from './messages.ts';

/**
 * Replaces a page whose code could not be downloaded (offline, or a deploy replaced the files
 * an open tab still refers to) or that failed while rendering. The browser caches a failed
 * import, so only a full reload can recover.
 */
export function PageErrorBoundary() {
  const { announce } = useAnnouncer();

  useEffect(() => {
    announce(pageLoadMessages.errorTitle, { politeness: 'assertive' });
  }, [announce]);

  return (
    <div className="space-y-4">
      <PageTitle>{pageLoadMessages.errorTitle}</PageTitle>
      <p>{pageLoadMessages.errorBody}</p>
      <Button
        onClick={() => {
          window.location.reload();
        }}
      >
        {pageLoadMessages.reload}
      </Button>
    </div>
  );
}
