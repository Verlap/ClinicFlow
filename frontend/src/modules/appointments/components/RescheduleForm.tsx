import { useQueryClient } from '@tanstack/react-query';
import { useId, useRef, useState, type SubmitEvent } from 'react';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import {
  describeApiError,
  errorMessages,
  isSlotOverlap,
} from '../../../shared/api/errorMessages.ts';
import { isIsoDate, todayInZone, toIsoDateInZone } from '../../../shared/lib/dates.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import { TextField } from '../../../shared/ui/TextField.tsx';
import { invalidateAvailability, type TimeSlot } from '../../providers/api.ts';
import { PENDING_LABEL, rescheduleMessages } from '../agendaMessages.ts';
import { useRescheduleAppointment, type Appointment } from '../api.ts';
import { appointmentErrors } from '../messages.ts';
import { SlotPicker } from './SlotPicker.tsx';

interface RescheduleFormProps {
  appointment: Appointment;
  /** Provider time zone: the date and the slots are read in it. */
  timeZone: string;
  /** Called after the API accepted the new slot; the parent announces it. */
  onRescheduled: (updated: Appointment) => void;
}

const SLOT_NAME = 'reschedule-slot';

/**
 * Moves an appointment to another free slot of the same provider.
 *
 * The form sits behind a disclosure button ("Cambiar fecha y hora", `aria-expanded`), so the
 * slot search, and its "N horarios disponibles." announcement, only happen when the user asks
 * for them; on arrival the page announces the navigation and nothing else.
 *
 * - Default date: the appointment's local date in the provider zone; `min` is today there.
 * - Client validation: a valid date and a slot are required. The error is shown under the
 *   control, announced (assertive) and focus goes to the first invalid control.
 * - Success: the form closes and focus returns to the disclosure button (the submit button is
 *   gone); the parent announces the new date.
 * - `409 slot_overlap`: assertive announcement, availability refetched, selection cleared. Focus
 *   stays on the submit button, which is never removed.
 * - Other failures (`422` business rules, network): the `describeApiError` text, assertive.
 */
export function RescheduleForm({ appointment, timeZone, onRescheduled }: RescheduleFormProps) {
  const { announce } = useAnnouncer();
  const queryClient = useQueryClient();
  const headingId = useId();
  const formId = useId();
  const toggleRef = useRef<HTMLButtonElement>(null);
  const formRef = useRef<HTMLFormElement>(null);
  const dateInputRef = useRef<HTMLInputElement>(null);
  const mutation = useRescheduleAppointment(appointment.id);

  const [isOpen, setIsOpen] = useState(false);
  const [date, setDate] = useState(() => toIsoDateInZone(appointment.starts_at, timeZone));
  const [slot, setSlot] = useState<TimeSlot | null>(null);
  const [dateError, setDateError] = useState<string | undefined>(undefined);
  const [slotError, setSlotError] = useState<string | undefined>(undefined);
  const hasValidDate = isIsoDate(date);

  function resetForm() {
    setDate(toIsoDateInZone(appointment.starts_at, timeZone));
    setSlot(null);
    setDateError(undefined);
    setSlotError(undefined);
    mutation.reset();
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (mutation.isPending) return;

    const nextDateError = hasValidDate ? undefined : rescheduleMessages.dateRequired;
    const nextSlotError =
      hasValidDate && slot === null ? rescheduleMessages.slotRequired : undefined;
    setDateError(nextDateError);
    setSlotError(nextSlotError);

    if (nextDateError !== undefined || nextSlotError !== undefined || slot === null) {
      announce(errorMessages.formErrors(1), { politeness: 'assertive' });
      const firstSlot = formRef.current?.querySelector<HTMLInputElement>(
        `input[name="${SLOT_NAME}"]`,
      );
      (nextSlotError !== undefined && firstSlot ? firstSlot : dateInputRef.current)?.focus();
      return;
    }

    mutation.mutate(
      { starts_at: slot.starts_at, ends_at: slot.ends_at },
      {
        onSuccess: (updated) => {
          setSlot(null);
          setIsOpen(false);
          toggleRef.current?.focus();
          onRescheduled(updated);
        },
        onError: (error) => {
          announce(describeApiError(error, { notFound: appointmentErrors.notFound }), {
            politeness: 'assertive',
          });
          if (isSlotOverlap(error)) {
            // The slot was taken meanwhile: drop it and show the current free slots.
            setSlot(null);
            void invalidateAvailability(queryClient, appointment.provider_id);
          }
        },
      },
    );
  }

  return (
    <section aria-labelledby={headingId} className="space-y-4">
      <h2 id={headingId} className="text-xl font-semibold text-slate-900">
        {rescheduleMessages.heading}
      </h2>
      <Button
        ref={toggleRef}
        variant="secondary"
        aria-expanded={isOpen}
        aria-controls={isOpen ? formId : undefined}
        onClick={() => {
          if (!isOpen) resetForm();
          setIsOpen(!isOpen);
        }}
      >
        {rescheduleMessages.toggle}
      </Button>

      {isOpen && (
        <form id={formId} ref={formRef} noValidate onSubmit={handleSubmit} className="space-y-4">
          <div className="max-w-xs">
            <TextField
              ref={dateInputRef}
              type="date"
              name="reschedule-date"
              label={rescheduleMessages.dateLabel}
              hint={rescheduleMessages.dateHint}
              value={date}
              min={todayInZone(timeZone)}
              error={dateError}
              onChange={(event) => {
                setDate(event.target.value);
                setSlot(null);
                setDateError(undefined);
                setSlotError(undefined);
                mutation.reset();
              }}
            />
          </div>

          {hasValidDate && (
            <SlotPicker
              providerId={appointment.provider_id}
              date={date}
              timeZone={timeZone}
              value={slot?.starts_at ?? null}
              name={SLOT_NAME}
              error={slotError}
              excludeStartsAt={appointment.starts_at}
              onChange={(nextSlot) => {
                setSlot(nextSlot);
                setSlotError(undefined);
                mutation.reset();
              }}
            />
          )}

          {mutation.isError && (
            <Alert tone="error">
              {describeApiError(mutation.error, { notFound: appointmentErrors.notFound })}
            </Alert>
          )}

          <Button type="submit" isPending={mutation.isPending} pendingLabel={PENDING_LABEL}>
            {rescheduleMessages.submit}
          </Button>
        </form>
      )}
    </section>
  );
}
