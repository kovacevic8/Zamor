import type { ComponentPropsWithRef, ReactNode } from "react";
import { cn } from "@/lib/cn";
import { Spinner } from "./Spinner";

export type ButtonVariant = "primary" | "secondary" | "ghost";

type ButtonProps = ComponentPropsWithRef<"button"> & {
  variant?: ButtonVariant;
  /** Shows a spinner, sets aria-busy and disables the button while a request is in flight. */
  loading?: boolean;
  fullWidth?: boolean;
  children: ReactNode;
};

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-primary text-primary-foreground border border-transparent hover:bg-primary-strong active:bg-primary-strong",
  secondary:
    "bg-surface text-foreground border border-border hover:bg-surface-muted active:bg-surface-muted",
  ghost: "bg-transparent text-primary border border-transparent hover:bg-primary-soft",
};

export function Button({
  variant = "primary",
  loading = false,
  fullWidth = false,
  type = "button",
  disabled,
  className,
  children,
  ...rest
}: ButtonProps) {
  const isDisabled = disabled || loading;
  return (
    <button
      type={type}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      data-variant={variant}
      className={cn(
        "inline-flex min-h-11 items-center justify-center gap-2 rounded-button px-4 py-2 text-base font-semibold",
        "transition-colors disabled:cursor-not-allowed disabled:opacity-60",
        VARIANT_CLASSES[variant],
        fullWidth && "w-full",
        className,
      )}
      {...rest}
    >
      {loading ? <Spinner size="sm" label="Working" /> : null}
      <span>{children}</span>
    </button>
  );
}
