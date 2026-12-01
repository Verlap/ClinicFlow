import { useLoadingAnnouncement } from '../../../shared/a11y/useLoadingAnnouncement.ts';
import { Button } from '../../../shared/ui/Button.tsx';
import { Alert } from '../../../shared/ui/Alert.tsx';
import { Spinner } from '../../../shared/ui/Spinner.tsx';
import { formatIsoDate, formatTime, type IsoDate } from '../../../shared/lib/dates.ts';
import { useAvailability, type TimeSlot } from '../../providers/api.ts';
import { slotPickerMessages } from '../messages.ts';

interface SlotPickerProps {
  providerId: string;
  /** Local calendar date of the provider. */
  date: IsoDate;
  /** Provider time zone; slots are shown in it. */
  timeZone: string;
  /** `starts_at` of the chosen slot, or `null`. */
  value: string | null;
  onChange: (slot: TimeSlot) => void;
  /** Radio group `name`; must be unique on the page. */
  name?: string;
  /** Error text from the parent form (e.g. "Elige un horario"). */
  error?: string | undefined;
  /** `starts_at` to leave out (e.g. the appointment's current slot when rescheduling). */
  excludeStartsAt?: string | undefined;
}

/**
 * Free slots of a provider on a date as a group of radio buttons (`fieldset` + `legend`), so
 * they are navigable with the arrow keys. The search is announced through the live region:
 * "Buscando horarios disponibles..." if it takes long, then the number of slots found.
 */
export function SlotPicker({
  providerId,
  date,
  timeZone,
  value,
  onChange,
  name = 'slot',
  error,
  excludeStartsAt,
}: SlotPickerProps) {
  const availability = useAvailability(providerId, date);
  const slots = (availability.data?.slots ?? []).filter(
    (slot) => slot.starts_at !== excludeStartsAt,
  );
  const errorId = `${name}-error`;

  // Only searches the user started are announced: a new provider or date (`isLoading`, first
  // load of that query) or "Reintentar" after an error. Background refetches (after booking,
  // rescheduling or a 409 invalidates availability) stay silent, so they never replace the
  // announcement of the action that caused them.
  const isUserSearch = availability.isLoading || (availability.isFetching && availability.isError);
  useLoadingAnnouncement(isUserSearch, {
    loadingMessage: slotPickerMessages.loading,
    doneMessage: () =>
      availability.isError ? slotPickerMessages.error : slotPickerMessages.found(slots.length),
  });

  return (
    <div aria-busy={availability.isFetching} className="space-y-3">
      {availability.isPending && <Spinner label={slotPickerMessages.loading} />}

      {availability.isError && (
        <Alert tone="error">
          <div className="flex flex-wrap items-center gap-3">
            <span>{slotPickerMessages.error}</span>
            <Button
              variant="secondary"
              onClick={() => {
                void availability.refetch();
              }}
            >
              {slotPickerMessages.retry}
            </Button>
          </div>
        </Alert>
      )}

      {availability.isSuccess && (
        <fieldset
          aria-describedby={error === undefined ? undefined : errorId}
          className="space-y-2"
        >
          <legend className="font-medium text-slate-900">
            {slotPickerMessages.legend(formatIsoDate(date))}
          </legend>
          {slots.length === 0 ? (
            <p>{slotPickerMessages.empty}</p>
          ) : (
            <div className="flex flex-wrap gap-2">
              {slots.map((slot) => {
                const id = `${name}-${slot.starts_at}`;
                return (
                  <div key={slot.starts_at}>
                    <input
                      type="radio"
                      id={id}
                      name={name}
                      value={slot.starts_at}
                      checked={value === slot.starts_at}
                      onChange={() => {
                        onChange(slot);
                      }}
                      className="peer sr-only"
                    />
                    <label
                      htmlFor={id}
                      className="block cursor-pointer rounded-md border border-slate-400 bg-white px-3 py-2 peer-checked:border-teal-700 peer-checked:bg-teal-700 peer-checked:text-white peer-focus-visible:outline-3 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-teal-700"
                    >
                      {formatTime(slot.starts_at, timeZone)}
                    </label>
                  </div>
                );
              })}
            </div>
          )}
          {error !== undefined && (
            <p id={errorId} className="text-sm font-medium text-rose-700">
              {error}
            </p>
          )}
        </fieldset>
      )}
    </div>
  );
}
