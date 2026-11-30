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

/** Previous / next pagination with the current position as text. */
export function Pagination({ page, pageSize, total, onPageChange, label }: PaginationProps) {
  const pages = pageCount(total, pageSize);

  return (
    <nav aria-label={label} className="flex flex-wrap items-center gap-3">
      <Button
        variant="secondary"
        disabled={page <= 1}
        onClick={() => {
          onPageChange(page - 1);
        }}
      >
        Página anterior
      </Button>
      <p>
        Página {page} de {pages}
      </p>
      <Button
        variant="secondary"
        disabled={page >= pages}
        onClick={() => {
          onPageChange(page + 1);
        }}
      >
        Página siguiente
      </Button>
    </nav>
  );
}
