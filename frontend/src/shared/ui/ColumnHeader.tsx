import type { ReactNode } from 'react';
import { nextSort, type Sort } from '../lib/sorting.ts';
import { SortAscendingIcon, SortDescendingIcon, UnsortedIcon } from './icons.tsx';

const cellClassName =
  'border-b border-zinc-200 bg-zinc-50 text-left text-xs font-semibold tracking-wide text-slate-500 uppercase';

/** Header of a table column that cannot be sorted. */
export function ColumnHeader({ children }: { children: ReactNode }) {
  return (
    <th scope="col" className={`${cellClassName} px-4 py-2.5`}>
      {children}
    </th>
  );
}

interface SortableColumnHeaderProps<Field extends string> {
  field: Field;
  sort: Sort<Field>;
  onSortChange: (sort: Sort<Field>) => void;
  children: ReactNode;
}

/**
 * Header with a button that sorts by its column; activating it again reverses the order. The
 * state goes in `aria-sort` on the sorted column only (ARIA APG, "Sortable Table"), so the
 * button's name stays the column name and the arrow is decorative.
 */
export function SortableColumnHeader<Field extends string>({
  field,
  sort,
  onSortChange,
  children,
}: SortableColumnHeaderProps<Field>) {
  const direction = sort.field === field ? sort.direction : undefined;
  const Icon =
    direction === undefined
      ? UnsortedIcon
      : direction === 'asc'
        ? SortAscendingIcon
        : SortDescendingIcon;

  return (
    <th
      scope="col"
      aria-sort={
        direction === undefined ? undefined : direction === 'asc' ? 'ascending' : 'descending'
      }
      className={cellClassName}
    >
      <button
        type="button"
        onClick={() => {
          onSortChange(nextSort(sort, field));
        }}
        className={`flex w-full items-center gap-1.5 px-4 py-2.5 text-left tracking-wide whitespace-nowrap uppercase hover:bg-zinc-100 hover:text-slate-900 ${direction === undefined ? '' : 'text-slate-900'}`}
      >
        {children}
        <Icon className={direction === undefined ? 'size-3.5 text-slate-400' : 'size-3.5'} />
      </button>
    </th>
  );
}
