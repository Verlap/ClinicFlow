/**
 * Visual loading indicator next to a text such as "Cargando citas...". It is hidden from
 * assistive technology: loading is announced by `useLoadingAnnouncement` and the container
 * carries `aria-busy`.
 */
export function Spinner({ label }: { label: string }) {
  return (
    <p className="flex items-center gap-2 text-slate-700">
      <span
        aria-hidden="true"
        className="inline-block size-4 animate-spin rounded-full border-2 border-zinc-300 border-t-teal-600"
      />
      {label}
    </p>
  );
}
