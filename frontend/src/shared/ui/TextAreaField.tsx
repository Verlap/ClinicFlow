import { type ComponentPropsWithRef, useId } from 'react';
import { FieldShell } from './FieldShell.tsx';
import { controlClassName, fieldAria, type FieldMessages } from './fieldProps.ts';

type TextAreaFieldProps = Omit<ComponentPropsWithRef<'textarea'>, 'id' | 'className'> &
  FieldMessages & {
    label: string;
    id?: string;
  };

/** Labelled `<textarea>`. */
export function TextAreaField({ label, hint, error, id, rows = 3, ...props }: TextAreaFieldProps) {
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
      <textarea
        id={fieldId}
        rows={rows}
        className={controlClassName}
        {...controlProps}
        {...props}
      />
    </FieldShell>
  );
}
