import { useId, useRef } from 'react';
import {
  useFieldArray,
  type Control,
  type FieldArrayWithId,
  type FieldErrors,
  type UseFormRegister,
} from 'react-hook-form';
import { VisuallyHidden } from '../../../shared/a11y/VisuallyHidden.tsx';
import { WEEKDAY_NAMES } from '../../../shared/lib/dates.ts';
import { Button } from '../../../shared/ui/Button.tsx';
import { SelectField } from '../../../shared/ui/SelectField.tsx';
import { TextField } from '../../../shared/ui/TextField.tsx';
import { PlusIcon, TrashIcon } from '../../../shared/ui/icons.tsx';
import { scheduleMessages as messages, weekdayName } from '../messages.ts';
import {
  emptyBlock,
  SLOT_MINUTES_OPTIONS,
  type ProviderFormValues,
  type WorkingBlockFormValues,
} from '../schemas.ts';

type BlockField = FieldArrayWithId<ProviderFormValues, 'working_blocks'>;

/**
 * Form path of a block field, e.g. `working_blocks.3.end_time`: the same path the backend uses in
 * `validation_error` details. The assertion only restores the template type that `String()` widens.
 */
function blockPath<K extends keyof WorkingBlockFormValues>(index: number, key: K) {
  return `working_blocks.${String(index)}.${key}` as `working_blocks.${number}.${K}`;
}
type BlockErrors = FieldErrors<ProviderFormValues>['working_blocks'];

interface WeeklyScheduleEditorProps {
  control: Control<ProviderFormValues>;
  register: UseFormRegister<ProviderFormValues>;
  errors: BlockErrors;
  /** Id of the element that receives focus when an error has no field of its own. */
  errorFocusId: string;
}

/**
 * Weekly schedule of a provider (docs/03, "Formularios accesibles"). The form value is the flat
 * `working_blocks` array the API expects, so a backend error on `working_blocks.3.end_time` maps
 * 1:1 onto a field; the editor only renders it grouped by day, one `fieldset` per weekday.
 *
 * Focus management:
 * - After adding a block, focus moves to its "Inicio" input (React Hook Form's `focusName`).
 * - After removing a block, its controls disappear, so focus moves to the "Agregar bloque"
 *   button of the same day: it is always present and keeps the user in that day.
 */
export function WeeklyScheduleEditor({
  control,
  register,
  errors,
  errorFocusId,
}: WeeklyScheduleEditorProps) {
  const { fields, append, remove } = useFieldArray({ control, name: 'working_blocks' });
  const addButtons = useRef<(HTMLButtonElement | null)[]>([]);
  const headingId = useId();

  // An error on the whole list (e.g. a backend detail on `working_blocks`) has no input.
  const listError = errors?.message ?? errors?.root?.message;

  function addBlock(weekday: number) {
    append(emptyBlock(weekday), { focusName: blockPath(fields.length, 'start_time') });
  }

  function removeBlock(index: number, weekday: number) {
    remove(index);
    addButtons.current[weekday]?.focus();
  }

  return (
    <section aria-labelledby={headingId} className="space-y-4">
      <h2 id={headingId} className="text-xl font-semibold text-slate-900">
        {messages.heading}
      </h2>
      <p className="text-sm text-slate-700">{messages.hint}</p>
      {listError !== undefined && (
        <p id={errorFocusId} tabIndex={-1} className="text-sm font-medium text-rose-700">
          {listError}
        </p>
      )}

      {WEEKDAY_NAMES.map((dayName, weekday) => (
        <DayFieldset
          key={dayName}
          weekday={weekday}
          blocks={fields
            .map((field, index) => ({ field, index }))
            .filter(({ field }) => field.weekday === weekday)}
          register={register}
          errors={errors}
          onAdd={() => {
            addBlock(weekday);
          }}
          onRemove={(index) => {
            removeBlock(index, weekday);
          }}
          addButtonRef={(node) => {
            addButtons.current[weekday] = node;
          }}
        />
      ))}
    </section>
  );
}

interface DayFieldsetProps {
  weekday: number;
  /** Blocks of this day with their index in the flat `working_blocks` array. */
  blocks: { field: BlockField; index: number }[];
  register: UseFormRegister<ProviderFormValues>;
  errors: BlockErrors;
  onAdd: () => void;
  onRemove: (index: number) => void;
  addButtonRef: (node: HTMLButtonElement | null) => void;
}

function DayFieldset({
  weekday,
  blocks,
  register,
  errors,
  onAdd,
  onRemove,
  addButtonRef,
}: DayFieldsetProps) {
  return (
    <fieldset className="space-y-3 rounded-md border border-slate-300 p-4">
      <legend className="px-1 text-lg font-semibold text-slate-900 capitalize">
        {weekdayName(weekday)}
      </legend>

      {blocks.length === 0 ? (
        <p className="text-sm text-slate-700">{messages.noBlocks}</p>
      ) : (
        blocks.map(({ field, index }, position) => {
          const number = position + 1;
          const blockErrors = errors?.[index];
          return (
            <fieldset
              key={field.id}
              className="grid gap-3 rounded-md border border-slate-200 p-3 sm:grid-cols-[1fr_1fr_1fr_auto] sm:items-end"
            >
              <legend className="px-1 font-medium text-slate-900">
                {messages.block(number)} <VisuallyHidden>{messages.ofDay(weekday)}</VisuallyHidden>
              </legend>
              <TextField
                label={messages.start}
                type="time"
                error={blockErrors?.start_time?.message}
                {...register(blockPath(index, 'start_time'))}
              />
              <TextField
                label={messages.end}
                type="time"
                error={blockErrors?.end_time?.message}
                {...register(blockPath(index, 'end_time'))}
              />
              <SelectField
                label={messages.slotMinutes}
                error={blockErrors?.slot_minutes?.message}
                {...register(blockPath(index, 'slot_minutes'), { valueAsNumber: true })}
              >
                {SLOT_MINUTES_OPTIONS.map((minutes) => (
                  <option key={minutes} value={minutes}>
                    {messages.slotOption(minutes)}
                  </option>
                ))}
              </SelectField>
              <Button
                variant="secondary"
                onClick={() => {
                  onRemove(index);
                }}
              >
                <TrashIcon />
                {messages.removeBlock}{' '}
                <VisuallyHidden>{messages.blockOfDay(number, weekday)}</VisuallyHidden>
              </Button>
            </fieldset>
          );
        })
      )}

      <Button variant="secondary" ref={addButtonRef} onClick={onAdd}>
        <PlusIcon />
        {messages.addBlock} <VisuallyHidden>{messages.toDay(weekday)}</VisuallyHidden>
      </Button>
    </fieldset>
  );
}
