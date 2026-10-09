import type { LabelHTMLAttributes, ReactNode } from "react";
import { cn } from "@/lib/cn";

type LabelProps = LabelHTMLAttributes<HTMLLabelElement> & {
  htmlFor: string;
  /** Adds a visible "(optional)" hint so required-ness is never colour-only. */
  optional?: boolean;
  children: ReactNode;
};

export function Label({ htmlFor, optional = false, className, children, ...rest }: LabelProps) {
  return (
    <label
      htmlFor={htmlFor}
      className={cn("block text-sm font-medium text-foreground", className)}
      {...rest}
    >
      {children}
      {optional ? <span className="ml-1 font-normal text-muted">(optional)</span> : null}
    </label>
  );
}
