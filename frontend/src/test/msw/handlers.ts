import { http, HttpResponse } from 'msw';
import type { components } from '../../shared/api/schema';
import { allowedTransitions, db, freeSlots, makeAppointment, overlaps } from './db.ts';

/** Base URL every handler matches; equals `test.env.VITE_API_URL` in `vite.config.ts`. */
export const API_URL = 'http://localhost:8000/api/v1';

/** Builds an absolute API URL for a handler, e.g. `apiUrl('/providers')`. */
export function apiUrl(path: string): string {
  return `${API_URL}${path}`;
}

type Schemas = components['schemas'];

/** Error envelope of the contract, for overrides in tests: `errorResponse(409, 'slot_overlap')`. */
export function errorResponse(
  status: number,
  code: string,
  message = 'Error de prueba.',
  details: Schemas['ErrorDetail'][] = [],
) {
  return HttpResponse.json<Schemas['ErrorResponse']>(
    { error: { code, message, details } },
    { status },
  );
}

function notFound() {
  return errorResponse(404, 'not_found', 'No encontrado.');
}

function page<T>(items: T[], url: URL) {
  const limit = Number(url.searchParams.get('limit') ?? 20);
  const offset = Number(url.searchParams.get('offset') ?? 0);
  return { items: items.slice(offset, offset + limit), total: items.length, limit, offset };
}

const collator = new Intl.Collator('es', { numeric: true, sensitivity: 'base' });

/**
 * Sorts like the API: `sort_by` (or `defaultField`) in `sort_dir`, text with digits compared by
 * value, and `undefined` always last. Ties keep the order of `items`.
 */
function sorted<T>(
  items: T[],
  url: URL,
  defaultField: string,
  valueOf: (item: T, field: string) => string | number | undefined,
): T[] {
  const field = url.searchParams.get('sort_by') ?? defaultField;
  const sign = url.searchParams.get('sort_dir') === 'desc' ? -1 : 1;
  return items.toSorted((a, b) => {
    const [left, right] = [valueOf(a, field), valueOf(b, field)];
    if (left === undefined || right === undefined) {
      return Number(left === undefined) - Number(right === undefined);
    }
    return sign * collator.compare(String(left), String(right));
  });
}

function providerSortValue(provider: Schemas['ProviderResponse'], field: string) {
  switch (field) {
    case 'specialty':
      return provider.specialty;
    case 'timezone':
      return provider.timezone;
    case 'schedule':
      return provider.working_blocks
        .map((block) => `${String(block.weekday)} ${block.start_time}`)
        .toSorted()[0];
    case 'status':
      return provider.is_active ? 0 : 1;
    default:
      return provider.full_name;
  }
}

const STATUS_ORDER = ['scheduled', 'confirmed', 'completed', 'cancelled', 'no_show'];

function appointmentSortValue(appointment: Schemas['AppointmentResponse'], field: string) {
  switch (field) {
    case 'patient_name':
      return appointment.patient_name;
    case 'provider_name':
      return db.providers.find((item) => item.id === appointment.provider_id)?.full_name;
    case 'status':
      return STATUS_ORDER.indexOf(appointment.status);
    default:
      return Date.parse(appointment.starts_at);
  }
}

let nextId = 1;
function newId(): string {
  const suffix = String(nextId).padStart(12, '0');
  nextId += 1;
  return `00000000-0000-4000-8000-${suffix}`;
}

/**
 * Default handlers: a small fake of the FastAPI backend over `db`. Individual tests override
 * them with `server.use(...)` (errors, delays); `resetHandlers` in `setup.ts` restores these.
 */
export const handlers = [
  http.get(apiUrl('/health'), () =>
    HttpResponse.json<Schemas['HealthResponse']>({
      status: 'ok',
      version: '0.1.0',
      environment: 'test',
    }),
  ),

  // Providers
  http.get(apiUrl('/providers'), ({ request }) => {
    const url = new URL(request.url);
    const activeOnly = url.searchParams.get('active_only') !== 'false';
    const specialty = url.searchParams.get('specialty')?.toLowerCase();
    const items = db.providers
      .filter((provider) => !activeOnly || provider.is_active)
      .filter(
        (provider) => specialty === undefined || provider.specialty.toLowerCase() === specialty,
      )
      .sort((a, b) => a.full_name.localeCompare(b.full_name));
    return HttpResponse.json<Schemas['ProviderPageResponse']>(
      page(sorted(items, url, 'full_name', providerSortValue), url),
    );
  }),

  http.post(apiUrl('/providers'), async ({ request }) => {
    const body = (await request.json()) as Schemas['RegisterProviderRequest'];
    const provider: Schemas['ProviderResponse'] = {
      id: newId(),
      full_name: body.full_name.trim(),
      specialty: body.specialty.trim(),
      timezone: body.timezone,
      is_active: true,
      working_blocks: body.working_blocks ?? [],
      created_at: new Date().toISOString(),
    };
    db.providers.push(provider);
    return HttpResponse.json(provider, { status: 201 });
  }),

  http.get(apiUrl('/providers/:id'), ({ params }) => {
    const provider = db.providers.find((item) => item.id === params.id);
    return provider === undefined ? notFound() : HttpResponse.json(provider);
  }),

  http.get(apiUrl('/providers/:id/availability'), ({ params, request }) => {
    const provider = db.providers.find((item) => item.id === params.id);
    if (provider === undefined) return notFound();
    const date = new URL(request.url).searchParams.get('date') ?? '';
    return HttpResponse.json({
      provider_id: provider.id,
      date,
      timezone: provider.timezone,
      slots: freeSlots(provider, date),
    } satisfies Schemas['ProviderAvailabilityResponse']);
  }),

  // Appointments
  http.get(apiUrl('/appointments'), ({ request }) => {
    const url = new URL(request.url);
    const status = url.searchParams.get('status');
    const providerId = url.searchParams.get('provider_id');
    const from = url.searchParams.get('date_from');
    const to = url.searchParams.get('date_to');
    const items = db.appointments
      .filter((item) => status === null || item.status === status)
      .filter((item) => providerId === null || item.provider_id === providerId)
      .filter((item) => from === null || new Date(item.starts_at) >= new Date(from))
      .filter((item) => to === null || new Date(item.starts_at) < new Date(to))
      .sort((a, b) => a.starts_at.localeCompare(b.starts_at));
    return HttpResponse.json<Schemas['AppointmentListResponse']>(
      page(sorted(items, url, 'starts_at', appointmentSortValue), url),
    );
  }),

  http.post(apiUrl('/appointments'), async ({ request }) => {
    const body = (await request.json()) as Schemas['AppointmentCreate'];
    if (!db.providers.some((provider) => provider.id === body.provider_id)) return notFound();
    if (overlaps(body.provider_id, body.starts_at, body.ends_at)) {
      return errorResponse(
        409,
        'slot_overlap',
        'El profesional ya tiene una cita activa en ese horario.',
      );
    }
    const appointment = makeAppointment({
      id: newId(),
      provider_id: body.provider_id,
      patient_name: body.patient_name,
      patient_email: body.patient_email,
      starts_at: new Date(body.starts_at).toISOString().replace('.000Z', 'Z'),
      ends_at: new Date(body.ends_at).toISOString().replace('.000Z', 'Z'),
      reason: body.reason ?? null,
    });
    db.appointments.push(appointment);
    return HttpResponse.json(appointment, {
      status: 201,
      headers: { Location: `/api/v1/appointments/${appointment.id}` },
    });
  }),

  http.get(apiUrl('/appointments/:id'), ({ params }) => {
    const appointment = db.appointments.find((item) => item.id === params.id);
    return appointment === undefined ? notFound() : HttpResponse.json(appointment);
  }),

  http.patch(apiUrl('/appointments/:id/reschedule'), async ({ params, request }) => {
    const index = db.appointments.findIndex((item) => item.id === params.id);
    const current = db.appointments[index];
    if (current === undefined) return notFound();
    const body = (await request.json()) as Schemas['AppointmentReschedule'];
    if (current.status !== 'scheduled' && current.status !== 'confirmed') {
      return errorResponse(422, 'invalid_status_transition', 'La cita ya no se puede reprogramar.');
    }
    if (overlaps(current.provider_id, body.starts_at, body.ends_at, current.id)) {
      return errorResponse(
        409,
        'slot_overlap',
        'El profesional ya tiene una cita activa en ese horario.',
      );
    }
    const updated = {
      ...current,
      starts_at: new Date(body.starts_at).toISOString().replace('.000Z', 'Z'),
      ends_at: new Date(body.ends_at).toISOString().replace('.000Z', 'Z'),
      updated_at: new Date().toISOString(),
    };
    db.appointments[index] = updated;
    return HttpResponse.json(updated);
  }),

  http.patch(apiUrl('/appointments/:id/status'), async ({ params, request }) => {
    const index = db.appointments.findIndex((item) => item.id === params.id);
    const current = db.appointments[index];
    if (current === undefined) return notFound();
    const { status } = (await request.json()) as Schemas['AppointmentStatusUpdate'];
    if (!current.allowed_transitions.includes(status)) {
      return errorResponse(422, 'invalid_status_transition', 'Transición de estado no permitida.');
    }
    const updated = {
      ...current,
      status,
      allowed_transitions: allowedTransitions(status),
      updated_at: new Date().toISOString(),
    };
    db.appointments[index] = updated;
    return HttpResponse.json(updated);
  }),
];
