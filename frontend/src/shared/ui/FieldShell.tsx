import type { ReactNode } from 'react';

interface FieldShellProps {
  id: string;
  label: string;
  hintId?: string | undefined;
  hint?: string | undefined;
  errorId?: string | undefined;
  error?: string | undefined;
  children: ReactNode;
}

/** Label, control, hint and error text laid out the same way for every field. */
export function FieldShell({ id, label, hintId, hint, errorId, error, children }: FieldShellProps) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block font-medium text-slate-900">
        {label}
      </label>
      {hint !== undefined && (
        <p id={hintId} className="text-sm text-slate-700">
          {hint}
        </p>
      )}
      {children}
      {error !== undefined && (
        <p id={errorId} className="text-sm font-medium text-rose-700">
          {error}
        </p>
      )}
    </div>
  );
}
