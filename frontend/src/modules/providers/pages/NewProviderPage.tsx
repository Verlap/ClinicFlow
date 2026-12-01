import { zodResolver } from '@hookform/resolvers/zod';
import { useEffect, useId, useRef, useState } from 'react';
import { useForm, type FieldErrors } from 'react-hook-form';
import { Link, useNavigate } from 'react-router';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import {
  describeApiError,
  errorMessages,
  isValidationError,
} from '../../../shared/api/errorMessages.ts';
import { applyServerValidationErrors, countFieldErrors } from '../../../shared/lib/forms.ts';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Button } from '../../../shared/ui/Button.tsx';
import { PageTitle } from '../../../shared/ui/PageTitle.tsx';
import { SelectField } from '../../../shared/ui/SelectField.tsx';
import { TextField } from '../../../shared/ui/TextField.tsx';
import { ArrowLeftIcon } from '../../../shared/ui/icons.tsx';
import { useRegisterProvider } from '../api.ts';
import { WeeklyScheduleEditor } from '../components/WeeklyScheduleEditor.tsx';
import { providerFormMessages as messages, providerTitles } from '../messages.ts';
import {
  providerFormDefaults,
  providerFormSchema,
  TIMEZONE_OPTIONS,
  type ProviderFormOutput,
  type ProviderFormValues,
} from '../schemas.ts';

/** Form fields that `validation_error` details of `POST /providers` may point at. */
const SERVER_FIELDS = ['full_name', 'specialty', 'timezone', 'working_blocks'] as const;

/**
 * Registration of a provider with its weekly schedule (`/providers/new`).
 *
 * - Invalid submit (client or `422 validation_error`): field errors with `aria-invalid` and
 *   `aria-describedby`, focus on the first invalid field in visual order and an assertive
 *   "El formulario tiene N errores..." announcement.
 * - Other failures (`422` business rules such as `overlapping_working_blocks`, network, `5xx`):
 *   assertive announcement plus a visual `Alert`; the typed values are kept.
 * - Success: polite "Profesional ... registrado", then navigation to the list (the
 *   `RouteAnnouncer` appends "Navegaste a Profesionales").
 */
export function NewProviderPage() {
  const { announce } = useAnnouncer();
  const navigate = useNavigate();
  const registerProvider = useRegisterProvider();
  const formRef = useRef<HTMLFormElement>(null);
  const scheduleErrorId = useId();
  const [formAlert, setFormAlert] = useState<string | null>(null);
  // Incremented to move focus to the first invalid field once the errors are rendered.
  const [focusRequest, setFocusRequest] = useState(0);

  const {
    control,
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<ProviderFormValues, unknown, ProviderFormOutput>({
    resolver: zodResolver(providerFormSchema),
    defaultValues: providerFormDefaults,
    // React Hook Form focuses in registration order, which is not the visual order once blocks
    // are added to several days; the effect below focuses in DOM order instead.
    shouldFocusError: false,
  });

  useEffect(() => {
    if (focusRequest === 0) return;
    const form = formRef.current;
    const firstInvalid = form?.querySelector<HTMLElement>('[aria-invalid="true"]');
    (firstInvalid ?? document.getElementById(scheduleErrorId))?.focus();
  }, [focusRequest, scheduleErrorId]);

  function onInvalid(fieldErrors: FieldErrors<ProviderFormValues>) {
    setFormAlert(null);
    announce(errorMessages.formErrors(countFieldErrors(fieldErrors)), {
      politeness: 'assertive',
    });
    setFocusRequest((value) => value + 1);
  }

  async function onValid(values: ProviderFormOutput) {
    setFormAlert(null);
    try {
      const provider = await registerProvider.mutateAsync(values);
      announce(messages.registered(provider.full_name));
      await navigate('/providers');
    } catch (error) {
      if (isValidationError(error)) {
        const mapped = applyServerValidationErrors(error, setError, SERVER_FIELDS);
        if (mapped > 0) {
          announce(errorMessages.formErrors(mapped), { politeness: 'assertive' });
          setFocusRequest((value) => value + 1);
          return;
        }
      }
      const message = describeApiError(error);
      setFormAlert(message);
      announce(message, { politeness: 'assertive' });
    }
  }

  return (
    <div className="max-w-3xl space-y-6">
      <PageTitle>{providerTitles.create}</PageTitle>

      {formAlert !== null && (
        <Alert tone="error" title={messages.errorTitle}>
          {formAlert}
        </Alert>
      )}

      <form
        ref={formRef}
        noValidate
        className="space-y-6"
        onSubmit={(event) => {
          void handleSubmit(onValid, onInvalid)(event);
        }}
      >
        <TextField
          label={messages.fullName}
          autoComplete="off"
          error={errors.full_name?.message}
          {...register('full_name')}
        />
        <TextField
          label={messages.specialty}
          autoComplete="off"
          error={errors.specialty?.message}
          {...register('specialty')}
        />
        <SelectField
          label={messages.timezone}
          hint={messages.timezoneHint}
          error={errors.timezone?.message}
          {...register('timezone')}
        >
          {TIMEZONE_OPTIONS.map((zone) => (
            <option key={zone.value} value={zone.value}>
              {zone.label}
            </option>
          ))}
        </SelectField>

        <WeeklyScheduleEditor
          control={control}
          register={register}
          errors={errors.working_blocks}
          errorFocusId={scheduleErrorId}
        />

        <div className="flex flex-wrap items-center gap-4">
          <Button
            type="submit"
            isPending={registerProvider.isPending}
            pendingLabel={messages.submitting}
          >
            {messages.submit}
          </Button>
          <Link
            to="/providers"
            className="inline-flex items-center gap-1.5 font-medium text-teal-700 underline underline-offset-4 hover:text-teal-900"
          >
            <ArrowLeftIcon />
            {messages.cancel}
          </Link>
        </div>
      </form>
    </div>
  );
}
