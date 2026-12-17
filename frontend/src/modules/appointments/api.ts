import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { apiFetch } from '../../shared/api/client.ts';
import type { components } from '../../shared/api/schema';
import { PAGE_SIZE, pageToOffset } from '../../shared/lib/pagination.ts';
import type { Sort } from '../../shared/lib/sorting.ts';
import { invalidateAvailability } from '../providers/api.ts';

/** Public API of the appointments module: types, query keys and TanStack Query hooks. */
export type Appointment = components['schemas']['AppointmentResponse'];
export type AppointmentPage = components['schemas']['AppointmentListResponse'];
export type AppointmentStatus = components['schemas']['AppointmentStatus'];
export type AppointmentSortField = components['schemas']['AppointmentSortField'];
export type CreateAppointmentRequest = components['schemas']['AppointmentCreate'];
export type RescheduleRequest = components['schemas']['AppointmentReschedule'];
export type StatusChangeTarget = components['schemas']['AppointmentStatusUpdate']['status'];

/** Filters of the agenda. Dates are UTC ISO instants (`startOfDayInZone`). */
export interface AppointmentListParams {
  page: number;
  sort: Sort<AppointmentSortField>;
  status?: AppointmentStatus | undefined;
  providerId?: string | undefined;
  dateFrom?: string | undefined;
  dateTo?: string | undefined;
}

export const appointmentKeys = {
  all: ['appointments'] as const,
  lists: () => [...appointmentKeys.all, 'list'] as const,
  list: (params: AppointmentListParams) => [...appointmentKeys.lists(), params] as const,
  detail: (id: string) => [...appointmentKeys.all, 'detail', id] as const,
};

export function useAppointments(params: AppointmentListParams) {
  return useQuery({
    queryKey: appointmentKeys.list(params),
    queryFn: ({ signal }) =>
      apiFetch<AppointmentPage>('/appointments', {
        signal,
        query: {
          limit: PAGE_SIZE,
          offset: pageToOffset(params.page),
          status: params.status,
          provider_id: params.providerId,
          date_from: params.dateFrom,
          date_to: params.dateTo,
          sort_by: params.sort.field,
          sort_dir: params.sort.direction,
        },
      }),
    // Keep the previous page on screen while filters or pages load (no layout jump).
    placeholderData: keepPreviousData,
  });
}

export function useAppointment(id: string | undefined) {
  return useQuery({
    queryKey: appointmentKeys.detail(id ?? ''),
    queryFn: ({ signal }) => apiFetch<Appointment>(`/appointments/${id ?? ''}`, { signal }),
    enabled: id !== undefined && id !== '',
  });
}

/** Refreshes lists and availability after any change; stores the returned appointment. */
function useOnAppointmentChanged() {
  const queryClient = useQueryClient();
  return async (appointment: Appointment) => {
    queryClient.setQueryData(appointmentKeys.detail(appointment.id), appointment);
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: appointmentKeys.lists() }),
      invalidateAvailability(queryClient, appointment.provider_id),
    ]);
  };
}

export function useCreateAppointment() {
  const onChanged = useOnAppointmentChanged();
  return useMutation({
    mutationFn: (body: CreateAppointmentRequest) =>
      apiFetch<Appointment>('/appointments', { method: 'POST', json: body }),
    onSuccess: onChanged,
  });
}

export function useRescheduleAppointment(id: string) {
  const onChanged = useOnAppointmentChanged();
  return useMutation({
    mutationFn: (body: RescheduleRequest) =>
      apiFetch<Appointment>(`/appointments/${id}/reschedule`, { method: 'PATCH', json: body }),
    onSuccess: onChanged,
  });
}

export function useChangeAppointmentStatus(id: string) {
  const onChanged = useOnAppointmentChanged();
  return useMutation({
    mutationFn: (status: StatusChangeTarget) =>
      apiFetch<Appointment>(`/appointments/${id}/status`, { method: 'PATCH', json: { status } }),
    onSuccess: onChanged,
  });
}
