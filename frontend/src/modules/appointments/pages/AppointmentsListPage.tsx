import { useEffect, useId, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import { useLoadingAnnouncement } from '../../../shared/a11y/useLoadingAnnouncement.ts';
import { describeApiError } from '../../../shared/api/errorMessages.ts';
import {
  addDays,
  CLINIC_TIMEZONE,
  isIsoDate,
  startOfDayInZone,
  type IsoDate,
} from '../../../shared/lib/dates.ts';
import { PAGE_SIZE, parsePage } from '../../../shared/lib/pagination.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { Pagination } from '../../../shared/ui/Pagination.tsx';
import { Spinner } from '../../../shared/ui/Spinner.tsx';
import { useProviderOptions, type Provider } from '../../providers/api.ts';
import { agendaMessages, isAppointmentStatus } from '../agendaMessages.ts';
import { useAppointments, type AppointmentListParams } from '../api.ts';
import { AppointmentFilters, type AgendaFilterValues } from '../components/AppointmentFilters.tsx';
import { AppointmentTable } from '../components/AppointmentTable.tsx';
import { appointmentTitles } from '../messages.ts';
import { PlusIcon, RetryIcon } from '../../../shared/ui/icons.tsx';

/**
 * Agenda: filters, table and pagination. Filters and page live in the query string
 * (`?status=confirmed&provider=<id>&from=2026-12-01&to=2026-12-31&page=2`; empty filters and
 * page 1 are left out), so the view can be reloaded and shared.
 *
 * Announcements:
 * - "Cargando citas..." (polite) when loading new results takes longer than 400 ms.
 * - The result count (polite) after every user action that changes the results: submitting or
 *   clearing filters, changing page, back/forward over those URLs, retrying after an error.
 *   It is not announced on the first load, where `RouteAnnouncer` already reads the page.
 * - Load failures (assertive), through `describeApiError`.
 */
export function AppointmentsListPage() {
  const { announce } = useAnnouncer();
  const resultsLabelId = useId();
  const [searchParams, setSearchParams] = useSearchParams();
  const filters = readFilters(searchParams);
  const page = parsePage(searchParams.get('page'));

  const appointments = useAppointments(toListParams(filters, page));
  const providers = useProviderOptions();
  const providerList: readonly Provider[] = providers.data ?? [];
  const providersById = new Map(providerList.map((provider) => [provider.id, provider]));

  // The visible results are being replaced: first load, new filters or page, or a retry.
  const isLoadingResults =
    appointments.isFetching &&
    (appointments.isPending || appointments.isPlaceholderData || appointments.isError);
  useLoadingAnnouncement(isLoadingResults, { loadingMessage: agendaMessages.loading });

  // Each explicit request (submit, clear, page, retry) bumps this, so submitting the same
  // filters again is announced too even though the URL does not change.
  const [requestCount, setRequestCount] = useState(0);
  const announcementKey = `${searchParams.toString()}#${String(requestCount)}`;
  const lastAnnouncedKey = useRef(announcementKey);
  const total = appointments.data?.total;
  const hasFreshResults = appointments.isSuccess && !appointments.isPlaceholderData;

  useEffect(() => {
    if (lastAnnouncedKey.current === announcementKey) return;
    if (!hasFreshResults || total === undefined) return;
    lastAnnouncedKey.current = announcementKey;
    announce(agendaMessages.resultCount(total));
  }, [announcementKey, hasFreshResults, total, announce]);

  const { error } = appointments;
  useEffect(() => {
    if (error !== null) {
      announce(describeApiError(error), { politeness: 'assertive' });
    }
  }, [error, announce]);

  function requestResults(values: AgendaFilterValues, nextPage: number) {
    setRequestCount((count) => count + 1);
    setSearchParams(toSearchParams(values, nextPage));
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <PageTitle>{appointmentTitles.list}</PageTitle>
        <Link
          to="/appointments/new"
          className="inline-flex items-center gap-2 rounded-md border border-teal-700 bg-teal-700 px-4 py-2 font-medium text-white shadow-sm hover:bg-teal-800"
        >
          <PlusIcon />
          {agendaMessages.newAppointment}
        </Link>
      </div>
      <p>{agendaMessages.intro}</p>

      <AppointmentFilters
        values={filters}
        providers={providerList}
        onSubmit={(values) => {
          requestResults(values, 1);
        }}
        onClear={() => {
          requestResults(emptyFilters, 1);
        }}
      />

      <section
        aria-labelledby={resultsLabelId}
        aria-busy={appointments.isFetching}
        className="space-y-4"
      >
        <h2 id={resultsLabelId} className="sr-only">
          {agendaMessages.resultsLabel}
        </h2>

        {appointments.isPending && <Spinner label={agendaMessages.loading} />}

        {appointments.isError && (
          <Alert tone="error">
            <div className="flex flex-wrap items-center gap-3">
              <span>{describeApiError(appointments.error)}</span>
              <Button
                variant="secondary"
                isPending={appointments.isFetching}
                pendingLabel={agendaMessages.loading}
                onClick={() => {
                  setRequestCount((count) => count + 1);
                  void appointments.refetch();
                }}
              >
                <RetryIcon />
                {agendaMessages.retry}
              </Button>
            </div>
          </Alert>
        )}

        {appointments.isSuccess &&
          (appointments.data.items.length === 0 ? (
            <p>{agendaMessages.empty}</p>
          ) : (
            <AppointmentTable
              appointments={appointments.data.items}
              total={appointments.data.total}
              providersById={providersById}
            />
          ))}

        {appointments.isSuccess && (appointments.data.total > PAGE_SIZE || page > 1) && (
          <Pagination
            label={agendaMessages.pagination}
            page={page}
            pageSize={PAGE_SIZE}
            total={appointments.data.total}
            onPageChange={(nextPage) => {
              requestResults(filters, nextPage);
            }}
          />
        )}
      </section>
    </div>
  );
}

const emptyFilters: AgendaFilterValues = { status: '', provider: '', from: '', to: '' };

/** Applied filters from the query string; unknown statuses and invalid dates are ignored. */
function readFilters(params: URLSearchParams): AgendaFilterValues {
  const status = params.get('status') ?? '';
  return {
    status: isAppointmentStatus(status) ? status : '',
    provider: params.get('provider') ?? '',
    from: readDate(params.get('from')),
    to: readDate(params.get('to')),
  };
}

function readDate(value: string | null): IsoDate {
  return value !== null && isIsoDate(value) ? value : '';
}

function toSearchParams(values: AgendaFilterValues, page: number): URLSearchParams {
  const params = new URLSearchParams();
  if (values.status !== '') params.set('status', values.status);
  if (values.provider !== '') params.set('provider', values.provider);
  if (values.from !== '') params.set('from', values.from);
  if (values.to !== '') params.set('to', values.to);
  if (page > 1) params.set('page', String(page));
  return params;
}

/**
 * API params. Calendar dates are read in the clinic's zone: "Desde" starts at its 00:00 and
 * "Hasta" is inclusive, so `date_to` is 00:00 of the following day (`[date_from, date_to)`).
 */
function toListParams(filters: AgendaFilterValues, page: number): AppointmentListParams {
  return {
    page,
    status: filters.status === '' ? undefined : filters.status,
    providerId: filters.provider === '' ? undefined : filters.provider,
    dateFrom: filters.from === '' ? undefined : startOfDayInZone(filters.from, CLINIC_TIMEZONE),
    dateTo:
      filters.to === '' ? undefined : startOfDayInZone(addDays(filters.to, 1), CLINIC_TIMEZONE),
  };
}
