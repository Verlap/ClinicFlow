type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'danger';

const toneClasses: Record<BadgeTone, string> = {
  neutral: 'border-slate-600 bg-slate-100 text-slate-900',
  info: 'border-blue-700 bg-blue-50 text-blue-950',
  success: 'border-green-700 bg-green-50 text-green-950',
  warning: 'border-amber-700 bg-amber-50 text-amber-950',
  danger: 'border-red-700 bg-red-50 text-red-950',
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
      className={`inline-block rounded-full border px-2.5 py-0.5 text-sm font-medium ${toneClasses[tone]}`}
    >
      {children}
    </span>
  );
}
