import { type ComponentPropsWithRef, type ReactNode, useId } from 'react';
import { FieldShell } from './FieldShell.tsx';
import { controlClassName, fieldAria, type FieldMessages } from './fieldProps.ts';

type SelectFieldProps = Omit<ComponentPropsWithRef<'select'>, 'id' | 'className'> &
  FieldMessages & {
    label: string;
    id?: string;
    children: ReactNode;
  };

/** Labelled native `<select>`; pass `<option>` elements as children. */
export function SelectField({
  label,
  hint,
  error,
  id,
  children,
  ...selectProps
}: SelectFieldProps) {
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
      <select id={fieldId} className={controlClassName} {...controlProps} {...selectProps}>
        {children}
      </select>
    </FieldShell>
  );
}
