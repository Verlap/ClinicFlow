import type { ReactNode } from 'react';

type AlertTone = 'info' | 'success' | 'error';

interface AlertProps {
  tone?: AlertTone;
  /** Optional bold heading shown above the body. */
  title?: string;
  children: ReactNode;
}

const toneClasses: Record<AlertTone, string> = {
  info: 'border-blue-700 bg-blue-50 text-blue-950',
  success: 'border-green-700 bg-green-50 text-green-950',
  error: 'border-red-700 bg-red-50 text-red-950',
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
