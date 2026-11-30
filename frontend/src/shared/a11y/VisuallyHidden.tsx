import type { ComponentPropsWithoutRef } from 'react';

type VisuallyHiddenProps = ComponentPropsWithoutRef<'span'>;

/**
 * Text available to assistive technologies but not shown on screen. It is not a live region:
 * announcements go through `useAnnouncer`.
 */
export function VisuallyHidden({ className, ...props }: VisuallyHiddenProps) {
  return (
    <span {...props} className={className === undefined ? 'sr-only' : `sr-only ${className}`} />
  );
}
