import { type ComponentPropsWithRef, useId } from 'react';
import { FieldShell } from './FieldShell.tsx';
import { controlClassName, fieldAria, type FieldMessages } from './fieldProps.ts';

type TextFieldProps = Omit<ComponentPropsWithRef<'input'>, 'id' | 'className'> &
  FieldMessages & {
    label: string;
    id?: string;
  };

/**
 * Labelled `<input>`. Works with React Hook Form's `register` (the `ref` prop is forwarded).
 * Use `type="date"` for calendar dates and `type="time"` for times.
 */
export function TextField({ label, hint, error, id, ...inputProps }: TextFieldProps) {
  const generatedId = useId();
  const fieldId = id ?? generatedId;
  const { hintId, errorId, controlProps } = fieldAria(fieldId, { hint, error });

  return (
    <FieldShell
      id={fieldId}
      label={label}
      hint={hint}
      hintId={hintId}
      error={error}
      errorId={errorId}
    >
      <input id={fieldId} className={controlClassName} {...controlProps} {...inputProps} />
    </FieldShell>
  );
}
