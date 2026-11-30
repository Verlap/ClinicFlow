import type { ComponentPropsWithRef } from 'react';

type ButtonVariant = 'primary' | 'secondary' | 'danger';

type ButtonProps = Omit<ComponentPropsWithRef<'button'>, 'className'> & {
  variant?: ButtonVariant;
  /**
   * While true the button is disabled and shows `pendingLabel` ("Guardando...") instead of its
   * children, so the state is visible and read by screen readers without moving focus.
   */
  isPending?: boolean;
  pendingLabel?: string;
};

const variantClasses: Record<ButtonVariant, string> = {
  primary: 'border-blue-800 bg-blue-800 text-white hover:bg-blue-900',
  secondary: 'border-slate-500 bg-white text-slate-900 hover:bg-slate-100',
  danger: 'border-red-800 bg-red-800 text-white hover:bg-red-900',
};

export function Button({
  variant = 'primary',
  isPending = false,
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
      className={`inline-flex items-center justify-center rounded-md border px-4 py-2 font-medium disabled:cursor-not-allowed disabled:opacity-70 aria-disabled:cursor-not-allowed aria-disabled:opacity-70 ${variantClasses[variant]}`}
      {...props}
    >
      {isPending && pendingLabel !== undefined ? pendingLabel : children}
    </button>
  );
}
