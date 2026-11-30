import type { FieldErrors, FieldValues, Path, UseFormSetError } from 'react-hook-form';
import { isApiError } from '../api/errors.ts';

/**
 * Counts the leaf errors of a React Hook Form `errors` object, including nested objects and
 * field arrays (`working_blocks.0.end_time`). Used for "El formulario tiene N errores".
 */
export function countFieldErrors(errors: FieldErrors | Record<string, unknown>): number {
  let count = 0;
  for (const value of Object.values(errors)) {
    if (typeof value !== 'object' || value === null) continue;
    if ('message' in value && typeof value.message === 'string') {
      count += 1;
      continue;
    }
    count += countFieldErrors(value);
  }
  return count;
}

/**
 * Maps the `details[].field` of a `422 validation_error` onto React Hook Form fields with
 * `setError`, focusing the first one. `details[].field` uses the API's dotted paths
 * (`patient_email`, `working_blocks.0.end_time`), which match the form when the form uses the
 * API field names; `fieldMap` renames the ones that differ. Returns how many errors were mapped;
 * details for unknown fields are ignored (the caller still announces the total).
 */
export function applyServerValidationErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  knownFields: readonly string[],
  fieldMap: Readonly<Record<string, Path<T>>> = {},
): number {
  if (!isApiError(error) || error.code !== 'validation_error') return 0;
  let mapped = 0;
  for (const detail of error.details) {
    const field = fieldMap[detail.field] ?? detail.field;
    const isKnown = knownFields.some((known) => field === known || field.startsWith(`${known}.`));
    if (!isKnown) continue;
    setError(
      field as Path<T>,
      { type: 'server', message: detail.message },
      { shouldFocus: mapped === 0 },
    );
    mapped += 1;
  }
  return mapped;
}
