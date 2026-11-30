import { pageCount } from '../lib/pagination.ts';
import { Button } from './Button.tsx';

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
 */
export function Pagination({ page, pageSize, total, onPageChange, label }: PaginationProps) {
  const pages = pageCount(total, pageSize);
  const isFirst = page <= 1;
  const isLast = page >= pages;

  return (
    <nav aria-label={label} className="flex flex-wrap items-center gap-3">
      <Button
        variant="secondary"
        aria-disabled={isFirst}
        onClick={() => {
          if (!isFirst) onPageChange(page - 1);
        }}
      >
        Página anterior
      </Button>
      <p>
        Página {page} de {pages}
      </p>
      <Button
        variant="secondary"
        aria-disabled={isLast}
        onClick={() => {
          if (!isLast) onPageChange(page + 1);
        }}
      >
        Página siguiente
      </Button>
    </nav>
  );
}
