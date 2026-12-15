import type { ComponentPropsWithRef, ReactNode } from "react";
import { cn } from "@/lib/cn";
import { FieldError } from "./FieldError";
import { Label } from "./Label";

export type InputProps = Omit<ComponentPropsWithRef<"input">, "id"> & {
  id: string;
  label: ReactNode;
  /** Short helper text shown under the label, e.g. "At least 8 characters". */
  hint?: ReactNode;
  error?: ReactNode;
  optional?: boolean;
};

export function Input({ id, label, hint, error, optional, className, ...rest }: InputProps) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className="ui-field flex flex-col gap-1">
      <Label htmlFor={id} optional={optional}>
        {label}
      </Label>
      {hint ? (
        <p id={hintId} className="text-sm text-muted">
          {hint}
        </p>
      ) : null}
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(
          "min-h-11 w-full rounded-button border bg-surface px-3 py-2 text-base text-foreground",
          "placeholder:text-muted",
          error ? "border-error" : "border-border",
          className,
        )}
        {...rest}
      />
      <FieldError id={errorId ?? `${id}-error`}>{error}</FieldError>
    </div>
  );
}
