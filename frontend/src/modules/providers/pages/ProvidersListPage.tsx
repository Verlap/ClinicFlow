import { useEffect, useId, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import { useLoadingAnnouncement } from '../../../shared/a11y/useLoadingAnnouncement.ts';
import { describeApiError } from '../../../shared/api/errorMessages.ts';
import { PAGE_SIZE, parsePage } from '../../../shared/lib/pagination.ts';
import { readSort, sortedMessage, writeSort, type Sort } from '../../../shared/lib/sorting.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { Pagination } from '../../../shared/ui/Pagination.tsx';
import { Spinner } from '../../../shared/ui/Spinner.tsx';
import { useProviders, type ProviderSortField } from '../api.ts';
import { ProviderTable } from '../components/ProviderTable.tsx';
import {
  providerListMessages as messages,
  providerSortLabels,
  providerTitles,
} from '../messages.ts';
import { PlusIcon, RetryIcon } from '../../../shared/ui/icons.tsx';

/** Query-string keys of the list: `?inactive=1&sort=specialty&dir=desc&page=2`. */
const INACTIVE_PARAM = 'inactive';
const PAGE_PARAM = 'page';

const SORT_FIELDS = Object.keys(providerSortLabels) as ProviderSortField[];
const DEFAULT_SORT_FIELD = 'full_name';

interface ListState {
  includeInactive: boolean;
  sort: Sort<ProviderSortField>;
  page: number;
}

/** Query string for a list state; defaults (active only, by name, page 1) are left out. */
function toSearchParams({ includeInactive, sort, page }: ListState): URLSearchParams {
  const params = new URLSearchParams();
  if (includeInactive) params.set(INACTIVE_PARAM, '1');
  writeSort(params, sort, DEFAULT_SORT_FIELD);
  if (page > 1) params.set(PAGE_PARAM, String(page));
  return params;
}

/**
 * Providers list (`/providers`). The "include inactive" filter, the sort and the page live in the
 * query string, so the view can be shared and reloaded. Loading is announced through
 * `useLoadingAnnouncement` and the result count only after the user changes the filter, the page
 * or retries; after sorting, the new order is announced instead. Failures are announced
 * (assertive) and shown with a retry button.
 */
export function ProvidersListPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const includeInactive = searchParams.get(INACTIVE_PARAM) === '1';
  const sort = readSort(searchParams, SORT_FIELDS, DEFAULT_SORT_FIELD);
  const page = parsePage(searchParams.get(PAGE_PARAM));
  const [announcesCount, setAnnouncesCount] = useState(false);
  const checkboxId = useId();
  const { announce } = useAnnouncer();

  const { data, error, isError, isFetching, isPending, isPlaceholderData, isSuccess, refetch } =
    useProviders({ page, sort, activeOnly: !includeInactive });

  useLoadingAnnouncement(isFetching, {
    loadingMessage: messages.loading,
    ...(announcesCount && !isError && data !== undefined
      ? { doneMessage: () => messages.found(data.total) }
      : {}),
  });

  // An effect, not `doneMessage`: an order already in the cache shows up without any loading.
  const sortMessage = sortedMessage(providerSortLabels[sort.field], sort.direction);
  const lastSortMessage = useRef(sortMessage);
  const hasFreshResults = isSuccess && !isPlaceholderData;
  useEffect(() => {
    if (!hasFreshResults || lastSortMessage.current === sortMessage) return;
    lastSortMessage.current = sortMessage;
    announce(sortMessage);
  }, [hasFreshResults, sortMessage, announce]);

  useEffect(() => {
    if (error !== null) {
      announce(describeApiError(error), { politeness: 'assertive' });
    }
  }, [error, announce]);

  function changeView(next: Partial<ListState>) {
    setAnnouncesCount(next.sort === undefined);
    setSearchParams(toSearchParams({ includeInactive, sort, page: 1, ...next }));
  }

  function retry() {
    setAnnouncesCount(true);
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
            changeView({ includeInactive: event.target.checked });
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
            sort={sort}
            onSortChange={(nextSort) => {
              changeView({ sort: nextSort });
            }}
          />
        )}

        {!isError && (total > PAGE_SIZE || page > 1) && (
          <Pagination
            page={page}
            pageSize={PAGE_SIZE}
            total={total}
            label={messages.pagination}
            onPageChange={(nextPage) => {
              changeView({ page: nextPage });
            }}
          />
        )}
      </div>
    </div>
  );
}
