import { zodResolver } from '@hookform/resolvers/zod';
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useController, useForm, useWatch, type SubmitErrorHandler } from 'react-hook-form';
import { useNavigate } from 'react-router';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import { useLoadingAnnouncement } from '../../../shared/a11y/useLoadingAnnouncement.ts';
import {
  describeApiError,
  errorMessages,
  isSlotOverlap,
  isValidationError,
} from '../../../shared/api/errorMessages.ts';
import {
  CLINIC_TIMEZONE,
  formatDateTime,
  isIsoDate,
  todayInZone,
} from '../../../shared/lib/dates.ts';
import { applyServerValidationErrors, countFieldErrors } from '../../../shared/lib/forms.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import { SelectField } from '../../../shared/ui/SelectField.tsx';
import { Spinner } from '../../../shared/ui/Spinner.tsx';
import { TextAreaField } from '../../../shared/ui/TextAreaField.tsx';
import { TextField } from '../../../shared/ui/TextField.tsx';
import {
  invalidateAvailability,
  useAvailability,
  useProviderOptions,
  type TimeSlot,
} from '../../providers/api.ts';
import { useCreateAppointment, type Appointment, type CreateAppointmentRequest } from '../api.ts';
import { newAppointmentMessages as messages } from '../newAppointmentMessages.ts';
import {
  createNewAppointmentSchema,
  emptyNewAppointmentValues,
  NEW_APPOINTMENT_API_FIELDS,
  type NewAppointmentFormValues,
  type NewAppointmentValues,
} from '../schemas.ts';
import { SlotPicker } from './SlotPicker.tsx';

/** Radio group `name` of the slot picker; also prefixes its error id. */
const SLOT_FIELD_NAME = 'new-appointment-slot';

/**
 * Focus target of the slot "field": the chosen radio, else the first one, else the picker's
 * retry button. Returns false when the picker shows no control (e.g. no slots that day).
 */
function focusSlotControl(container: HTMLElement): boolean {
  const target =
    container.querySelector<HTMLElement>('input[type="radio"]:checked') ??
    container.querySelector<HTMLElement>('input[type="radio"]') ??
    container.querySelector<HTMLElement>('button');
  target?.focus();
  return target !== null;
}

/**
 * Booking form (docs/03, "Crear cita"): provider -> date -> free slot -> patient data. Client
 * validation with Zod, server errors mapped onto the fields, every outcome announced through
 * the live region and shown in an `Alert`. On success it announces the new appointment and
 * redirects to its detail page.
 */
export function NewAppointmentForm() {
  const { announce } = useAnnouncer();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const providers = useProviderOptions({ activeOnly: true });
  const createAppointment = useCreateAppointment();
  const [submitError, setSubmitError] = useState<string | null>(null);
  const [created, setCreated] = useState<Appointment | null>(null);

  const providerList = useMemo(() => providers.data ?? [], [providers.data]);
  const schema = useMemo(
    () =>
      createNewAppointmentSchema({
        minDateFor: (providerId) =>
          todayInZone(
            providerList.find((provider) => provider.id === providerId)?.timezone ??
              CLINIC_TIMEZONE,
          ),
      }),
    [providerList],
  );

  const {
    control,
    register,
    handleSubmit,
    setValue,
    setError,
    setFocus,
    clearErrors,
    trigger,
    formState: { errors },
  } = useForm<NewAppointmentFormValues, unknown, NewAppointmentValues>({
    resolver: zodResolver(schema),
    defaultValues: emptyNewAppointmentValues,
    shouldFocusError: true,
  });

  const providerId = useWatch({ control, name: 'provider_id' });
  const date = useWatch({ control, name: 'date' });
  const selectedProvider = providerList.find((provider) => provider.id === providerId);
  const timeZone = selectedProvider?.timezone ?? CLINIC_TIMEZONE;
  const minDate = todayInZone(timeZone);
  const showSlots = selectedProvider !== undefined && isIsoDate(date) && date >= minDate;

  // Same query (and cache entry) as the SlotPicker; read here to know whether its list (and the
  // slot error it renders) is on screen.
  const availability = useAvailability(
    showSlots ? providerId : undefined,
    showSlots ? date : undefined,
  );

  function clearSlot() {
    setValue('starts_at', '');
    setValue('ends_at', '');
    clearErrors('starts_at');
  }

  // Fields register in the order they appear on screen, so `shouldFocusError` (which follows
  // registration order) focuses the first invalid control.
  const providerField = register('provider_id', { onChange: clearSlot });
  const dateField = register('date', {
    onChange: (event: { target: { value: string } }) => {
      clearSlot();
      const value = event.target.value;
      // A complete date is checked right away, so a past one shows its error instead of an
      // empty slot area (and the error goes away once the date is fixed).
      if (isIsoDate(value)) void trigger('date');
    },
  });
  const { field: slotField } = useController({ control, name: 'starts_at' });
  const patientNameField = register('patient_name');
  const patientEmailField = register('patient_email');
  const reasonField = register('reason');

  const slotContainer = useRef<HTMLDivElement | null>(null);
  function focusSlots() {
    const container = slotContainer.current;
    if (container === null || !focusSlotControl(container)) setFocus('date');
  }

  // After a 409 the slot list is refetched; focus moves to it once the fresh list is on screen
  // (focusing earlier could land on the slot that is about to disappear). The counter is bumped
  // when the refetch has finished, so the render it triggers already shows the new slots.
  const [slotFocusRequest, setSlotFocusRequest] = useState(0);
  useEffect(() => {
    const container = slotContainer.current;
    if (slotFocusRequest > 0 && container !== null) focusSlotControl(container);
  }, [slotFocusRequest]);

  // Success: announce, then redirect; RouteAnnouncer appends "Navegaste a ..." after it. While
  // redirecting the picker is unmounted (see `isRedirecting` below), so the booked day's refetched
  // slots never flash on screen, and the submit button keeps its pending label until the page
  // changes.
  const redirected = useRef(false);
  useEffect(() => {
    if (created === null || redirected.current) return;
    redirected.current = true;
    announce(messages.created(created.patient_name, formatDateTime(created.starts_at, timeZone)));
    void navigate(`/appointments/${created.id}`);
  }, [created, timeZone, announce, navigate]);

  useLoadingAnnouncement(providers.isPending, { loadingMessage: messages.providersLoading });

  useEffect(() => {
    if (providers.isError) announce(messages.providersError, { politeness: 'assertive' });
  }, [providers.isError, providers.errorUpdatedAt, announce]);

  function reportError(message: string) {
    setSubmitError(message);
    announce(message, { politeness: 'assertive' });
  }

  function handleApiError(error: unknown, bookedProviderId: string) {
    if (isSlotOverlap(error)) {
      reportError(errorMessages.slotOverlap);
      clearSlot();
      void invalidateAvailability(queryClient, bookedProviderId).then(() => {
        setSlotFocusRequest((request) => request + 1);
      });
      return;
    }
    if (isValidationError(error)) {
      const mapped = applyServerValidationErrors(error, setError, NEW_APPOINTMENT_API_FIELDS, {
        ends_at: 'starts_at',
      });
      if (mapped > 0) {
        reportError(errorMessages.formErrors(mapped));
        return;
      }
    }
    reportError(describeApiError(error, { notFound: messages.providerNotFound }));
  }

  async function onValid(values: NewAppointmentValues) {
    setSubmitError(null);
    const body: CreateAppointmentRequest = {
      provider_id: values.provider_id,
      patient_name: values.patient_name,
      patient_email: values.patient_email,
      starts_at: values.starts_at,
      ends_at: values.ends_at,
      reason: values.reason === '' ? null : values.reason,
    };
    try {
      setCreated(await createAppointment.mutateAsync(body));
    } catch (error) {
      handleApiError(error, values.provider_id);
    }
  }

  const onInvalid: SubmitErrorHandler<NewAppointmentFormValues> = (formErrors) => {
    setSubmitError(null);
    announce(errorMessages.formErrors(countFieldErrors(formErrors)), { politeness: 'assertive' });
  };

  const slotError = errors.starts_at?.message;
  const isRedirecting = created !== null;

  return (
    <form
      noValidate
      onSubmit={(event) => {
        void handleSubmit(onValid, onInvalid)(event);
      }}
      className="max-w-2xl space-y-8"
    >
      <fieldset className="space-y-5">
        <legend className="mb-2 text-xl font-semibold text-slate-900">
          {messages.scheduleLegend}
        </legend>

        <div className="space-y-2" aria-busy={providers.isPending}>
          <SelectField
            label={messages.provider}
            disabled={!providers.isSuccess}
            error={errors.provider_id?.message}
            {...providerField}
          >
            <option value="">{messages.providerPlaceholder}</option>
            {providerList.map((provider) => (
              <option key={provider.id} value={provider.id}>
                {provider.full_name} ({provider.specialty})
              </option>
            ))}
          </SelectField>
          {providers.isPending && <Spinner label={messages.providersLoading} />}
          {providers.isError && (
            <Alert tone="error">
              <div className="flex flex-wrap items-center gap-3">
                <span>{messages.providersError}</span>
                <Button
                  variant="secondary"
                  onClick={() => {
                    void providers.refetch();
                  }}
                >
                  {messages.providersRetry}
                </Button>
              </div>
            </Alert>
          )}
          {providers.isSuccess && providerList.length === 0 && (
            <Alert tone="info">{messages.noProviders}</Alert>
          )}
        </div>

        <TextField
          type="date"
          label={messages.date}
          hint={selectedProvider === undefined ? undefined : messages.dateHint(timeZone)}
          min={minDate}
          error={errors.date?.message}
          {...dateField}
        />

        <div
          ref={(node) => {
            slotContainer.current = node;
            // Gives React Hook Form a focus target for the slot (invalid submit, server error).
            slotField.ref(node === null ? null : { focus: focusSlots });
          }}
        >
          {isRedirecting ? null : showSlots ? (
            <>
              <SlotPicker
                providerId={providerId}
                date={date}
                timeZone={timeZone}
                name={SLOT_FIELD_NAME}
                value={slotField.value === '' ? null : slotField.value}
                onChange={(slot: TimeSlot) => {
                  slotField.onChange(slot.starts_at);
                  setValue('ends_at', slot.ends_at);
                }}
                error={slotError}
              />
              {/* The picker only shows the error with its list; keep it visible otherwise. */}
              {slotError !== undefined && !availability.isSuccess && (
                <p className="text-sm font-medium text-rose-700">{slotError}</p>
              )}
            </>
          ) : (
            <p className="text-slate-700">{messages.slotsPrompt}</p>
          )}
        </div>
      </fieldset>

      <fieldset className="space-y-5">
        <legend className="mb-2 text-xl font-semibold text-slate-900">
          {messages.patientLegend}
        </legend>
        <TextField
          label={messages.patientName}
          autoComplete="name"
          error={errors.patient_name?.message}
          {...patientNameField}
        />
        <TextField
          type="email"
          label={messages.patientEmail}
          autoComplete="email"
          error={errors.patient_email?.message}
          {...patientEmailField}
        />
        <TextAreaField
          label={messages.reason}
          hint={messages.reasonHint}
          error={errors.reason?.message}
          {...reasonField}
        />
      </fieldset>

      {submitError !== null && (
        <Alert tone="error" title={messages.errorTitle}>
          {submitError}
        </Alert>
      )}

      <Button
        type="submit"
        // Stays pending from the request until the redirect.
        isPending={createAppointment.isPending || isRedirecting}
        pendingLabel={messages.submitting}
      >
        {messages.submit}
      </Button>
    </form>
  );
}
