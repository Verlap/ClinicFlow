import type { ComponentPropsWithRef } from 'react';

type ButtonVariant = 'primary' | 'secondary' | 'danger';
type ButtonSize = 'md' | 'icon';

type ButtonProps = Omit<ComponentPropsWithRef<'button'>, 'className'> & {
  variant?: ButtonVariant;
  /**
   * While true the button is disabled and shows `pendingLabel` ("Guardando...") instead of its
   * children, so the state is visible and read by screen readers without moving focus.
   */
  isPending?: boolean;
  pendingLabel?: string;
  /** `icon`: square button for a single icon; it then needs an `aria-label`. */
  size?: ButtonSize;
};

const variantClasses: Record<ButtonVariant, string> = {
  primary: 'border-teal-700 bg-teal-700 text-white shadow-sm hover:bg-teal-800',
  secondary: 'border-slate-400 bg-white text-slate-900 shadow-sm hover:bg-zinc-100',
  danger: 'border-rose-700 bg-rose-700 text-white shadow-sm hover:bg-rose-800',
};

const sizeClasses: Record<ButtonSize, string> = {
  md: 'gap-2 px-4 py-2',
  icon: 'size-10',
};

export function Button({
  variant = 'primary',
  isPending = false,
  size = 'md',
  pendingLabel,
  disabled,
  type = 'button',
  children,
  ...props
}: ButtonProps) {
  return (
    <button
      type={type}
      disabled={disabled === true || isPending}
      className={`inline-flex items-center justify-center rounded-md border font-medium disabled:cursor-not-allowed disabled:opacity-70 aria-disabled:cursor-not-allowed aria-disabled:opacity-70 ${sizeClasses[size]} ${variantClasses[variant]}`}
      {...props}
    >
      {isPending && pendingLabel !== undefined ? pendingLabel : children}
    </button>
  );
}
