import { useId, useRef, useState, type SubmitEvent } from 'react';
import { useAnnouncer } from '../../../shared/a11y/useAnnouncer.ts';
import { errorMessages } from '../../../shared/api/errorMessages.ts';
import type { IsoDate } from '../../../shared/lib/dates.ts';
import { Button } from '../../../shared/ui/Button.tsx';
import { SelectField } from '../../../shared/ui/SelectField.tsx';
import { TextField } from '../../../shared/ui/TextField.tsx';
import type { Provider } from '../../providers/api.ts';
import { filterMessages, isAppointmentStatus } from '../agendaMessages.ts';
import type { AppointmentStatus } from '../api.ts';
import { statusLabels } from '../messages.ts';

/** Filters of the agenda as they live in the query string; `''` means "no filter". */
export interface AgendaFilterValues {
  status: AppointmentStatus | '';
  provider: string;
  /** `YYYY-MM-DD` or `''`. */
  from: IsoDate;
  /** `YYYY-MM-DD` or `''`; inclusive. */
  to: IsoDate;
}

interface AppointmentFiltersProps {
  /** Filters currently applied (read from the URL). */
  values: AgendaFilterValues;
  /** Every provider, active or not, for the provider select. */
  providers: readonly Provider[];
  onSubmit: (values: AgendaFilterValues) => void;
  onClear: () => void;
}

const statusOptions = Object.entries(statusLabels).filter(
  (entry): entry is [AppointmentStatus, string] => isAppointmentStatus(entry[0]),
);

/**
 * Filter form of the agenda. The draft lives in local state and is only applied on submit, so
 * the list does not refetch on every keystroke. When the applied filters change from outside
 * (back/forward, "Limpiar filtros") the draft is reset to them without remounting the form, so
 * focus stays on the control the user just used.
 */
export function AppointmentFilters({
  values,
  providers,
  onSubmit,
  onClear,
}: AppointmentFiltersProps) {
  const { announce } = useAnnouncer();
  const headingId = useId();
  const toInputRef = useRef<HTMLInputElement>(null);
  const [draft, setDraft] = useState(values);
  const [rangeError, setRangeError] = useState<string | undefined>(undefined);
  const [appliedValues, setAppliedValues] = useState(values);

  // Adjusting state while rendering (React docs, "Storing information from previous renders").
  if (!sameFilters(appliedValues, values)) {
    setAppliedValues(values);
    setDraft(values);
    setRangeError(undefined);
  }

  function handleSubmit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (draft.from !== '' && draft.to !== '' && draft.to < draft.from) {
      setRangeError(filterMessages.invalidRange);
      announce(errorMessages.formErrors(1), { politeness: 'assertive' });
      toInputRef.current?.focus();
      return;
    }
    setRangeError(undefined);
    onSubmit(draft);
  }

  return (
    <section aria-labelledby={headingId} className="rounded-md border border-slate-300 p-4">
      <h2 id={headingId} className="mb-3 text-xl font-semibold text-slate-900">
        {filterMessages.heading}
      </h2>
      <form noValidate onSubmit={handleSubmit} className="space-y-4">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <SelectField
            label={filterMessages.status}
            name="status"
            value={draft.status}
            onChange={(event) => {
              const { value } = event.target;
              setDraft({ ...draft, status: isAppointmentStatus(value) ? value : '' });
            }}
          >
            <option value="">{filterMessages.allStatuses}</option>
            {statusOptions.map(([status, label]) => (
              <option key={status} value={status}>
                {label}
              </option>
            ))}
          </SelectField>

          <SelectField
            label={filterMessages.provider}
            name="provider"
            value={draft.provider}
            onChange={(event) => {
              setDraft({ ...draft, provider: event.target.value });
            }}
          >
            <option value="">{filterMessages.allProviders}</option>
            {providers.map((provider) => (
              <option key={provider.id} value={provider.id}>
                {provider.is_active
                  ? provider.full_name
                  : filterMessages.inactiveProvider(provider.full_name)}
              </option>
            ))}
          </SelectField>

          <TextField
            label={filterMessages.from}
            type="date"
            name="from"
            value={draft.from}
            onChange={(event) => {
              setDraft({ ...draft, from: event.target.value });
            }}
          />

          <TextField
            ref={toInputRef}
            label={filterMessages.to}
            type="date"
            name="to"
            value={draft.to}
            min={draft.from === '' ? undefined : draft.from}
            error={rangeError}
            onChange={(event) => {
              setDraft({ ...draft, to: event.target.value });
            }}
          />
        </div>

        <div className="flex flex-wrap gap-3">
          <Button type="submit">{filterMessages.submit}</Button>
          <Button
            variant="secondary"
            onClick={() => {
              setRangeError(undefined);
              setDraft(emptyFilters);
              onClear();
            }}
          >
            {filterMessages.clear}
          </Button>
        </div>
      </form>
    </section>
  );
}

const emptyFilters: AgendaFilterValues = { status: '', provider: '', from: '', to: '' };

function sameFilters(a: AgendaFilterValues, b: AgendaFilterValues): boolean {
  return a.status === b.status && a.provider === b.provider && a.from === b.from && a.to === b.to;
}
