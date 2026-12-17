import { describe, expect, it } from 'vitest';
import { nextSort, readSort, writeSort, type Sort } from '../sorting.ts';

const FIELDS = ['name', 'date'] as const;
type Field = (typeof FIELDS)[number];

function query(sort: Sort<Field>): string {
  const params = new URLSearchParams();
  writeSort(params, sort, 'name');
  return params.toString();
}

describe('sorting', () => {
  it('reverses the sorted column and starts any other one ascending', () => {
    expect(nextSort<Field>({ field: 'name', direction: 'asc' }, 'name').direction).toBe('desc');
    expect(nextSort<Field>({ field: 'name', direction: 'desc' }, 'name').direction).toBe('asc');
    expect(nextSort<Field>({ field: 'name', direction: 'desc' }, 'date')).toEqual({
      field: 'date',
      direction: 'asc',
    });
  });

  it('leaves the defaults out of the query string and reads back what it writes', () => {
    expect(query({ field: 'name', direction: 'asc' })).toBe('');
    expect(query({ field: 'name', direction: 'desc' })).toBe('dir=desc');
    expect(query({ field: 'date', direction: 'desc' })).toBe('sort=date&dir=desc');
    expect(readSort(new URLSearchParams('sort=date&dir=desc'), FIELDS, 'name')).toEqual({
      field: 'date',
      direction: 'desc',
    });
  });

  it('falls back to the default order for unknown values', () => {
    expect(readSort(new URLSearchParams('sort=other&dir=up'), FIELDS, 'name')).toEqual({
      field: 'name',
      direction: 'asc',
    });
  });
});
