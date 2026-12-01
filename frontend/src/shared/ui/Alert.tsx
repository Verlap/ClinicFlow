import type { ReactNode } from 'react';

type AlertTone = 'info' | 'success' | 'error';

interface AlertProps {
  tone?: AlertTone;
  /** Optional bold heading shown above the body. */
  title?: string;
  children: ReactNode;
}

const toneClasses: Record<AlertTone, string> = {
  info: 'border-indigo-600 bg-indigo-50 text-indigo-950',
  success: 'border-emerald-600 bg-emerald-50 text-emerald-950',
  error: 'border-rose-600 bg-rose-50 text-rose-950',
};

/**
 * Visual counterpart of an announcement. It has no `role="alert"` or `aria-live` on purpose:
 * the `LiveRegion` system makes the announcement, so screen readers do not hear it twice.
 * Tone is conveyed by the border and the text, never by color alone.
 */
export function Alert({ tone = 'info', title, children }: AlertProps) {
  return (
    <div className={`rounded-md border-l-4 px-4 py-3 ${toneClasses[tone]}`}>
      {title !== undefined && <p className="font-semibold">{title}</p>}
      <div>{children}</div>
    </div>
  );
}
