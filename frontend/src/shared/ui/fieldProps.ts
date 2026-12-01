/** Shared wiring of form fields: ids and ARIA attributes for hint and error texts. */
export interface FieldMessages {
  /** Help text shown under the label, always read with the control. */
  hint?: string | undefined;
  /** Validation error; marks the control `aria-invalid` and is read with it. */
  error?: string | undefined;
}

export function fieldAria(id: string, { hint, error }: FieldMessages) {
  const hintId = hint === undefined ? undefined : `${id}-hint`;
  const errorId = error === undefined ? undefined : `${id}-error`;
  const describedBy = [errorId, hintId].filter((value) => value !== undefined).join(' ');
  return {
    hintId,
    errorId,
    controlProps: {
      'aria-invalid': error === undefined ? undefined : true,
      'aria-describedby': describedBy === '' ? undefined : describedBy,
    },
  };
}

export const controlClassName =
  'block w-full rounded-md border border-slate-500 bg-white px-3 py-2 text-slate-900 aria-invalid:border-rose-600 aria-invalid:border-2 disabled:bg-zinc-100 disabled:text-slate-600';
