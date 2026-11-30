/** Page size of every paginated list (the API's default `limit`). */
export const PAGE_SIZE = 20;

/** Number of pages for `total` items; at least 1 so an empty list still reads "Página 1 de 1". */
export function pageCount(total: number, pageSize: number = PAGE_SIZE): number {
  return Math.max(1, Math.ceil(total / pageSize));
}

/** API `offset` for a 1-based page. */
export function pageToOffset(page: number, pageSize: number = PAGE_SIZE): number {
  return (page - 1) * pageSize;
}

/** Reads a 1-based page from the query string; anything invalid is page 1. */
export function parsePage(value: string | null): number {
  const page = Number(value);
  return Number.isInteger(page) && page >= 1 ? page : 1;
}
