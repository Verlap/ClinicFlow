/** Sort state of a list. `field` values are the API's `sort_by` values. */
export type SortDirection = 'asc' | 'desc';

export interface Sort<Field extends string> {
  field: Field;
  direction: SortDirection;
}

/** Query-string keys of a sorted list: `?sort=patient_name&dir=desc`. */
const SORT_PARAM = 'sort';
const DIRECTION_PARAM = 'dir';

/** Activating the sorted column reverses it; any other column starts ascending. */
export function nextSort<Field extends string>(current: Sort<Field>, field: Field): Sort<Field> {
  const reverse = current.field === field && current.direction === 'asc';
  return { field, direction: reverse ? 'desc' : 'asc' };
}

/** Reads the sort from the query string; an unknown column falls back to `defaultField`. */
export function readSort<Field extends string>(
  params: URLSearchParams,
  fields: readonly Field[],
  defaultField: NoInfer<Field>,
): Sort<Field> {
  const requested = params.get(SORT_PARAM);
  return {
    field: fields.find((field) => field === requested) ?? defaultField,
    direction: params.get(DIRECTION_PARAM) === 'desc' ? 'desc' : 'asc',
  };
}

/** Writes the sort to the query string; the defaults (`defaultField`, ascending) are left out. */
export function writeSort<Field extends string>(
  params: URLSearchParams,
  sort: Sort<Field>,
  defaultField: NoInfer<Field>,
): void {
  if (sort.field !== defaultField) params.set(SORT_PARAM, sort.field);
  if (sort.direction === 'desc') params.set(DIRECTION_PARAM, 'desc');
}

/** Announced (polite) after the user sorts a list. */
export function sortedMessage(column: string, direction: SortDirection): string {
  return `Ordenado por ${column}, ${direction === 'asc' ? 'ascendente' : 'descendente'}`;
}
