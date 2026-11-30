import type { components } from '../../shared/api/schema';

/**
 * In-memory backend for MSW handlers. It follows docs/04-api-contract.md closely enough for
 * component tests: filters, pagination, status transitions and slot overlap. `resetDb()` runs
 * after every test (see `setup.ts`), so tests can mutate it freely.
 */
type Provider = components['schemas']['ProviderResponse'];
type Appointment = components['schemas']['AppointmentResponse'];
type AppointmentStatus = components['schemas']['AppointmentStatus'];
type WorkingBlock = components['schemas']['WorkingBlockSchema'];

/** Time zone of every fixture provider. Fixture appointments are in December 2026. */
export const FIXTURE_TIMEZONE = 'America/Bogota';

export const ids = {
  laura: '8c1e1f5e-3b2a-4f0f-9d43-3a3f6d9b1a10',
  andres: '2d7b9a4c-6e1f-4c8a-b3d2-5f0e7a9c1b20',
  inactive: '5a1d2c3b-4e5f-4a6b-8c7d-9e0f1a2b3c40',
  anaAppointment: '0b6a3c1d-5a7e-4a84-a3a9-1f2c8f1f7e55',
  carlosAppointment: '1c7b4d2e-6b8f-4b95-b4ba-2a3d9f2a8f66',
  cancelledAppointment: '2d8c5e3f-7c9a-4ca6-85cb-3b4eaf3b9a77',
} as const;

/** Monday to Friday, 08:00-12:00, 30 min slots. */
const weekdayMornings: WorkingBlock[] = [0, 1, 2, 3, 4].map((weekday) => ({
  weekday,
  start_time: '08:00',
  end_time: '12:00',
  slot_minutes: 30,
}));

function initialProviders(): Provider[] {
  return [
    {
      id: ids.andres,
      full_name: 'Andrés Rojas',
      specialty: 'Pediatría',
      timezone: FIXTURE_TIMEZONE,
      is_active: true,
      working_blocks: weekdayMornings,
      created_at: '2026-11-01T15:00:00Z',
    },
    {
      id: ids.laura,
      full_name: 'Laura Gómez',
      specialty: 'Medicina general',
      timezone: FIXTURE_TIMEZONE,
      is_active: true,
      working_blocks: weekdayMornings,
      created_at: '2026-11-01T15:00:00Z',
    },
    {
      id: ids.inactive,
      full_name: 'Marta Ruiz',
      specialty: 'Dermatología',
      timezone: FIXTURE_TIMEZONE,
      is_active: false,
      working_blocks: [],
      created_at: '2026-11-01T15:00:00Z',
    },
  ];
}

const TRANSITIONS: Record<AppointmentStatus, AppointmentStatus[]> = {
  scheduled: ['confirmed', 'cancelled', 'no_show'],
  confirmed: ['completed', 'cancelled', 'no_show'],
  completed: [],
  cancelled: [],
  no_show: [],
};

export function allowedTransitions(status: AppointmentStatus): AppointmentStatus[] {
  return TRANSITIONS[status];
}

export function makeAppointment(overrides: Partial<Appointment> & { id: string }): Appointment {
  const status = overrides.status ?? 'scheduled';
  return {
    provider_id: ids.laura,
    patient_name: 'Paciente de prueba',
    patient_email: 'paciente@example.com',
    starts_at: '2026-12-02T15:00:00Z',
    ends_at: '2026-12-02T15:30:00Z',
    reason: null,
    created_at: '2026-11-28T15:00:00Z',
    updated_at: '2026-11-28T15:00:00Z',
    ...overrides,
    status,
    allowed_transitions: allowedTransitions(status),
  };
}

function initialAppointments(): Appointment[] {
  return [
    makeAppointment({
      id: ids.anaAppointment,
      provider_id: ids.laura,
      patient_name: 'Ana Pérez',
      patient_email: 'ana.perez@example.com',
      // Miércoles 2 de diciembre, 10:00 en Bogotá.
      starts_at: '2026-12-02T15:00:00Z',
      ends_at: '2026-12-02T15:30:00Z',
      reason: 'Control anual',
    }),
    makeAppointment({
      id: ids.carlosAppointment,
      provider_id: ids.andres,
      patient_name: 'Carlos Díaz',
      patient_email: 'carlos.diaz@example.com',
      starts_at: '2026-12-03T14:00:00Z',
      ends_at: '2026-12-03T14:30:00Z',
      status: 'confirmed',
    }),
    makeAppointment({
      id: ids.cancelledAppointment,
      provider_id: ids.laura,
      patient_name: 'Elena Vargas',
      patient_email: 'elena.vargas@example.com',
      starts_at: '2026-12-04T13:00:00Z',
      ends_at: '2026-12-04T13:30:00Z',
      status: 'cancelled',
    }),
  ];
}

export const db = {
  providers: initialProviders(),
  appointments: initialAppointments(),
};

export function resetDb(): void {
  db.providers = initialProviders();
  db.appointments = initialAppointments();
}

/** Bogotá is UTC-5 all year (no DST), which keeps slot math simple in the fake backend. */
const BOGOTA_OFFSET_HOURS = 5;

/**
 * Free slots of a provider on a local date: its working blocks for that weekday minus active
 * appointments. Inactive providers have none. No "past" filtering: fixtures live in the future.
 */
export function freeSlots(provider: Provider, date: string) {
  if (!provider.is_active) return [];
  const [year = 0, month = 1, day = 1] = date.split('-').map(Number);
  const weekday = (new Date(Date.UTC(year, month - 1, day)).getUTCDay() + 6) % 7;
  const busy = new Set(
    db.appointments
      .filter(
        (appointment) =>
          appointment.provider_id === provider.id &&
          (appointment.status === 'scheduled' || appointment.status === 'confirmed'),
      )
      .map((appointment) => new Date(appointment.starts_at).toISOString()),
  );
  const slots: { starts_at: string; ends_at: string }[] = [];
  for (const block of provider.working_blocks.filter((item) => item.weekday === weekday)) {
    const [startHour = 0, startMinute = 0] = block.start_time.split(':').map(Number);
    const [endHour = 0, endMinute = 0] = block.end_time.split(':').map(Number);
    const blockEnd = Date.UTC(year, month - 1, day, endHour + BOGOTA_OFFSET_HOURS, endMinute);
    let start = Date.UTC(year, month - 1, day, startHour + BOGOTA_OFFSET_HOURS, startMinute);
    while (start + block.slot_minutes * 60_000 <= blockEnd) {
      const end = start + block.slot_minutes * 60_000;
      const startsAt = new Date(start).toISOString();
      if (!busy.has(startsAt)) {
        slots.push({
          starts_at: startsAt.replace('.000Z', 'Z'),
          ends_at: new Date(end).toISOString().replace('.000Z', 'Z'),
        });
      }
      start = end;
    }
  }
  return slots;
}

/** True when an active appointment of the provider overlaps `[startsAt, endsAt)`. */
export function overlaps(providerId: string, startsAt: string, endsAt: string, ignoreId?: string) {
  const start = new Date(startsAt).getTime();
  const end = new Date(endsAt).getTime();
  return db.appointments.some(
    (appointment) =>
      appointment.id !== ignoreId &&
      appointment.provider_id === providerId &&
      (appointment.status === 'scheduled' || appointment.status === 'confirmed') &&
      new Date(appointment.starts_at).getTime() < end &&
      start < new Date(appointment.ends_at).getTime(),
  );
}
