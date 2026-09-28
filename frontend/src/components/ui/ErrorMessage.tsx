import type { ReactNode } from "react";
import { cn } from "@/lib/cn";

type ErrorMessageProps = {
  title?: ReactNode;
  children: ReactNode;
  className?: string;
};

/** Request-level error. role="alert" announces it immediately when it appears. */
export function ErrorMessage({ title, children, className }: ErrorMessageProps) {
  return (
    <div
      role="alert"
      className={cn(
        "rounded-lg border border-error bg-error-soft px-4 py-3 text-sm text-foreground",
        className,
      )}
    >
      {title ? <p className="font-semibold">{title}</p> : null}
      <div>{children}</div>
    </div>
  );
}
