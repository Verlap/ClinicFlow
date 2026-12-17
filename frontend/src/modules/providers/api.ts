import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '../../shared/api/client.ts';
import type { components } from '../../shared/api/schema';
import { PAGE_SIZE, pageToOffset } from '../../shared/lib/pagination.ts';
import type { Sort } from '../../shared/lib/sorting.ts';
import type { IsoDate } from '../../shared/lib/dates.ts';

/**
 * Public API of the providers module: types, query keys and TanStack Query hooks. Other
 * modules (appointments) import from this file only.
 */
export type Provider = components['schemas']['ProviderResponse'];
export type ProviderSortField = components['schemas']['ProviderSortField'];
export type ProviderPage = components['schemas']['ProviderPageResponse'];
export type WorkingBlock = components['schemas']['WorkingBlockSchema'];
export type RegisterProviderRequest = components['schemas']['RegisterProviderRequest'];
export type Availability = components['schemas']['ProviderAvailabilityResponse'];
export type TimeSlot = components['schemas']['TimeSlotResponse'];

export interface ProviderListParams {
  page: number;
  sort: Sort<ProviderSortField>;
  activeOnly?: boolean;
  specialty?: string | undefined;
}

export const providerKeys = {
  all: ['providers'] as const,
  lists: () => [...providerKeys.all, 'list'] as const,
  list: (params: ProviderListParams) => [...providerKeys.lists(), params] as const,
  /** Every provider in one request, for selects and name/zone lookups. */
  options: () => [...providerKeys.all, 'options'] as const,
  detail: (id: string) => [...providerKeys.all, 'detail', id] as const,
  availability: (id: string, date: IsoDate) =>
    [...providerKeys.all, 'availability', id, date] as const,
};

/** Upper bound the API accepts for `limit`; enough for the clinic's provider list. */
const MAX_LIMIT = 100;

export function useProviders(params: ProviderListParams) {
  return useQuery({
    queryKey: providerKeys.list(params),
    queryFn: ({ signal }) =>
      apiFetch<ProviderPage>('/providers', {
        signal,
        query: {
          limit: PAGE_SIZE,
          offset: pageToOffset(params.page),
          active_only: params.activeOnly ?? true,
          specialty: params.specialty,
          sort_by: params.sort.field,
          sort_dir: params.sort.direction,
        },
      }),
    placeholderData: keepPreviousData,
  });
}

/**
 * All providers, active or not (up to 100), for selects and for showing provider names and
 * time zones next to appointments. Pass `activeOnly` to offer only bookable providers.
 */
export function useProviderOptions({ activeOnly = false }: { activeOnly?: boolean } = {}) {
  return useQuery({
    queryKey: providerKeys.options(),
    queryFn: ({ signal }) =>
      apiFetch<ProviderPage>('/providers', {
        signal,
        query: { limit: MAX_LIMIT, offset: 0, active_only: false },
      }),
    select: (page) =>
      activeOnly ? page.items.filter((provider) => provider.is_active) : page.items,
  });
}

export function useProvider(id: string | undefined) {
  return useQuery({
    queryKey: providerKeys.detail(id ?? ''),
    queryFn: ({ signal }) => apiFetch<Provider>(`/providers/${id ?? ''}`, { signal }),
    enabled: id !== undefined && id !== '',
  });
}

/** Free slots of a provider on a local calendar date. Disabled until both are chosen. */
export function useAvailability(providerId: string | undefined, date: IsoDate | undefined) {
  return useQuery({
    queryKey: providerKeys.availability(providerId ?? '', date ?? ''),
    queryFn: ({ signal }) =>
      apiFetch<Availability>(`/providers/${providerId ?? ''}/availability`, {
        signal,
        query: { date },
      }),
    enabled: providerId !== undefined && providerId !== '' && date !== undefined && date !== '',
    // Slots change as soon as someone books; never show a stale list.
    staleTime: 0,
  });
}

export function useRegisterProvider() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: RegisterProviderRequest) =>
      apiFetch<Provider>('/providers', { method: 'POST', json: body }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: providerKeys.all });
    },
  });
}

/** Invalidates cached availability (e.g. after a `409 slot_overlap` or a booking). */
export function invalidateAvailability(
  queryClient: ReturnType<typeof useQueryClient>,
  providerId?: string,
) {
  return queryClient.invalidateQueries({
    queryKey:
      providerId === undefined
        ? [...providerKeys.all, 'availability']
        : [...providerKeys.all, 'availability', providerId],
  });
}
