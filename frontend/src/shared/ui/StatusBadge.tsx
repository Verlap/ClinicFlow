type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger';

const toneClasses: Record<BadgeTone, { badge: string; dot: string }> = {
  neutral: { badge: 'bg-zinc-100 text-slate-700 ring-slate-500/30', dot: 'bg-slate-500' },
  info: { badge: 'bg-indigo-50 text-indigo-700 ring-indigo-600/30', dot: 'bg-indigo-500' },
  success: { badge: 'bg-emerald-50 text-emerald-700 ring-emerald-600/30', dot: 'bg-emerald-500' },
  warning: { badge: 'bg-amber-50 text-amber-800 ring-amber-600/30', dot: 'bg-amber-500' },
  danger: { badge: 'bg-rose-50 text-rose-700 ring-rose-600/30', dot: 'bg-rose-500' },
};

/** Short status label. The text carries the meaning; the color only reinforces it. */
export function StatusBadge({
  tone = 'neutral',
  children,
}: {
  tone?: BadgeTone;
  children: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap ring-1 ring-inset ${toneClasses[tone].badge}`}
    >
      <span aria-hidden="true" className={`size-1.5 rounded-full ${toneClasses[tone].dot}`} />
      {children}
    </span>
  );
}
