import { pageCount } from '../lib/pagination.ts';
import { Button } from './Button.tsx';
import { ChevronLeftIcon, ChevronRightIcon } from './icons.tsx';

const PREVIOUS_LABEL = 'Página anterior';
const NEXT_LABEL = 'Página siguiente';

interface PaginationProps {
  /** 1-based current page. */
  page: number;
  pageSize: number;
  total: number;
  onPageChange: (page: number) => void;
  /** Accessible name of the navigation landmark, e.g. "Paginación de citas". */
  label: string;
}

/**
 * Previous / next pagination with the current position as text. The edge buttons use
 * `aria-disabled` instead of `disabled`: reaching the last page with "Página siguiente" would
 * otherwise disable the focused button and drop keyboard focus to the document.
 *
 * The buttons only show a chevron: `aria-label` gives them their name for screen readers and
 * voice control, and `title` shows the same text as a tooltip on hover.
 */
export function Pagination({ page, pageSize, total, onPageChange, label }: PaginationProps) {
  const pages = pageCount(total, pageSize);
  const isFirst = page <= 1;
  const isLast = page >= pages;

  return (
    <nav aria-label={label} className="flex flex-wrap items-center gap-3">
      <Button
        variant="secondary"
        size="icon"
        aria-label={PREVIOUS_LABEL}
        title={PREVIOUS_LABEL}
        aria-disabled={isFirst}
        onClick={() => {
          if (!isFirst) onPageChange(page - 1);
        }}
      >
        <ChevronLeftIcon className="size-5" />
      </Button>
      <p className="text-sm font-medium text-slate-700 tabular-nums">
        Página {page} de {pages}
      </p>
      <Button
        variant="secondary"
        size="icon"
        aria-label={NEXT_LABEL}
        title={NEXT_LABEL}
        aria-disabled={isLast}
        onClick={() => {
          if (!isLast) onPageChange(page + 1);
        }}
      >
        <ChevronRightIcon className="size-5" />
      </Button>
    </nav>
  );
}
