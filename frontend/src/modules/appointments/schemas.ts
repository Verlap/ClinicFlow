import { z } from 'zod';
import { isIsoDate, type IsoDate } from '../../shared/lib/dates.ts';
import { newAppointmentValidation as messages } from './newAppointmentMessages.ts';

export const PATIENT_NAME_MIN = 2;
export const PATIENT_NAME_MAX = 120;
export const REASON_MAX = 500;

interface NewAppointmentSchemaOptions {
  /** First bookable date for a provider: today in its time zone. */
  minDateFor: (providerId: string) => IsoDate;
}

/**
 * Booking form. Field names follow the API (`provider_id`, `starts_at`, `patient_email`...) so
 * `422 validation_error` details map onto them directly; `date` is the only UI-only field.
 *
 * The slot is only required once provider and date are valid: before that no slot list is on
 * screen, so its error could not be shown next to a control (and the announced error count
 * would not match the visible errors).
 */
export function createNewAppointmentSchema({ minDateFor }: NewAppointmentSchemaOptions) {
  return z
    .object({
      provider_id: z.string({ error: messages.providerRequired }).min(1, messages.providerRequired),
      date: z.string({ error: messages.dateRequired }).min(1, messages.dateRequired),
      starts_at: z.string(),
      ends_at: z.string(),
      patient_name: z
        .string({ error: messages.nameRequired })
        .trim()
        .min(1, messages.nameRequired)
        .min(PATIENT_NAME_MIN, messages.nameTooShort)
        .max(PATIENT_NAME_MAX, messages.nameTooLong),
      patient_email: z
        .string({ error: messages.emailRequired })
        .trim()
        .min(1, messages.emailRequired)
        .pipe(z.email(messages.emailInvalid)),
      reason: z.string().trim().max(REASON_MAX, messages.reasonTooLong),
    })
    .superRefine((values, context) => {
      if (values.date === '') return;
      if (!isIsoDate(values.date)) {
        context.addIssue({ code: 'custom', path: ['date'], message: messages.dateInvalid });
        return;
      }
      if (values.date < minDateFor(values.provider_id)) {
        context.addIssue({ code: 'custom', path: ['date'], message: messages.datePast });
        return;
      }
      if (values.provider_id !== '' && values.starts_at === '') {
        context.addIssue({ code: 'custom', path: ['starts_at'], message: messages.slotRequired });
      }
    });
}

export type NewAppointmentSchema = ReturnType<typeof createNewAppointmentSchema>;
/** Values as the form holds them (untrimmed strings). */
export type NewAppointmentFormValues = z.input<NewAppointmentSchema>;
/** Values after validation (trimmed). */
export type NewAppointmentValues = z.output<NewAppointmentSchema>;

export const emptyNewAppointmentValues: NewAppointmentFormValues = {
  provider_id: '',
  date: '',
  starts_at: '',
  ends_at: '',
  patient_name: '',
  patient_email: '',
  reason: '',
};

/** API field names of `POST /appointments` that have a control in the form. */
export const NEW_APPOINTMENT_API_FIELDS = [
  'provider_id',
  'starts_at',
  'patient_name',
  'patient_email',
  'reason',
] as const;
