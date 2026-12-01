import { useEffect, useId, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import { useLoadingAnnouncement } from '../../../shared/a11y/useLoadingAnnouncement.ts';
import { describeApiError } from '../../../shared/api/errorMessages.ts';
import { PAGE_SIZE, parsePage } from '../../../shared/lib/pagination.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { Pagination } from '../../../shared/ui/Pagination.tsx';
import { Spinner } from '../../../shared/ui/Spinner.tsx';
import { useProviders } from '../api.ts';
import { ProviderTable } from '../components/ProviderTable.tsx';
import { providerListMessages as messages, providerTitles } from '../messages.ts';
import { PlusIcon, RetryIcon } from '../../../shared/ui/icons.tsx';

/** Query-string keys of the list: `?inactive=1&page=2`. */
const INACTIVE_PARAM = 'inactive';
const PAGE_PARAM = 'page';

interface ListState {
  includeInactive: boolean;
  page: number;
}

/** Query string for a list state; defaults (active only, page 1) are left out. */
function toSearchParams({ includeInactive, page }: ListState): URLSearchParams {
  const params = new URLSearchParams();
  if (includeInactive) params.set(INACTIVE_PARAM, '1');
  if (page > 1) params.set(PAGE_PARAM, String(page));
  return params;
}

/**
 * Providers list (`/providers`). The "include inactive" filter and the page live in the query
 * string, so the view can be shared and reloaded. Loading is announced through
 * `useLoadingAnnouncement` and the result count only after the user changes the filter, the page
 * or retries; failures are announced (assertive) and shown with a retry button.
 */
export function ProvidersListPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const includeInactive = searchParams.get(INACTIVE_PARAM) === '1';
  const page = parsePage(searchParams.get(PAGE_PARAM));
  const [userChangedView, setUserChangedView] = useState(false);
  const checkboxId = useId();
  const { announce } = useAnnouncer();

  const { data, error, isError, isFetching, isPending, refetch } = useProviders({
    page,
    activeOnly: !includeInactive,
  });

  useLoadingAnnouncement(isFetching, {
    loadingMessage: messages.loading,
    ...(userChangedView && !isError && data !== undefined
      ? { doneMessage: () => messages.found(data.total) }
      : {}),
  });

  useEffect(() => {
    if (error !== null) {
      announce(describeApiError(error), { politeness: 'assertive' });
    }
  }, [error, announce]);

  function changeView(next: ListState) {
    setUserChangedView(true);
    setSearchParams(toSearchParams(next));
  }

  function retry() {
    setUserChangedView(true);
    void refetch();
  }

  const total = data?.total ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <PageTitle>{providerTitles.list}</PageTitle>
        <Link
          to="/providers/new"
          className="inline-flex items-center gap-2 rounded-md border border-teal-700 bg-teal-700 px-4 py-2 font-medium text-white shadow-sm hover:bg-teal-800"
        >
          <PlusIcon />
          {messages.newProvider}
        </Link>
      </div>
      <p className="text-slate-600">{messages.intro}</p>

      <div className="flex items-center gap-2">
        <input
          id={checkboxId}
          type="checkbox"
          className="size-4 accent-teal-700"
          checked={includeInactive}
          onChange={(event) => {
            changeView({ includeInactive: event.target.checked, page: 1 });
          }}
        />
        <label htmlFor={checkboxId} className="font-medium text-slate-900">
          {messages.includeInactive}
        </label>
      </div>

      <div aria-busy={isFetching} className="space-y-4">
        {isError ? (
          <Alert tone="error" title={messages.loadErrorTitle}>
            <p>{describeApiError(error)}</p>
            <div className="mt-3">
              <Button variant="secondary" onClick={retry}>
                <RetryIcon />
                {messages.retry}
              </Button>
            </div>
          </Alert>
        ) : isPending ? (
          <Spinner label={messages.loading} />
        ) : data.items.length === 0 ? (
          <div className="space-y-1 text-slate-800">
            <p>{messages.empty}</p>
            {!includeInactive && <p>{messages.emptyActiveHint}</p>}
          </div>
        ) : (
          <ProviderTable
            providers={data.items}
            caption={includeInactive ? messages.captionWithInactive : messages.caption}
          />
        )}

        {!isError && (total > PAGE_SIZE || page > 1) && (
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={total}
            label={messages.pagination}
            onPageChange={(nextPage) => {
              changeView({ includeInactive, page: nextPage });
            }}
          />
        )}
      </div>
    </div>
  );
}
