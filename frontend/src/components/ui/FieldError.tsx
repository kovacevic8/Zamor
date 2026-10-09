import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type FieldErrorProps = {
  /** Must match the input's aria-describedby so the message is read with the field. */
  id: string;
  children?: ReactNode;
  className?: string;
};

/** Inline validation message. Renders nothing when there is no error. */
export function FieldError({ id, children, className }: FieldErrorProps) {
  if (!children) return null;
  return (
    <p id={id} className={cn("mt-1 text-sm text-error", className)}>
      {children}
    </p>
  );
}
