import type { ComponentPropsWithRef, ReactNode } from "react";
import { cn } from "@/lib/cn";
import { FieldError } from "./FieldError";
import { Label } from "./Label";

export type SelectOption = { value: string; label: string };

export type SelectProps = Omit<ComponentPropsWithRef<"select">, "id"> & {
  id: string;
  label: ReactNode;
  options: readonly SelectOption[];
  hint?: ReactNode;
  error?: ReactNode;
  optional?: boolean;
};

export function Select({
  id,
  label,
  options,
  hint,
  error,
  optional,
  className,
  ...rest
}: SelectProps) {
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
      <select
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(
          "min-h-11 w-full rounded-lg border bg-surface px-3 py-2 text-base text-foreground",
          error ? "border-error" : "border-border",
          className,
        )}
        {...rest}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
      <FieldError id={errorId ?? `${id}-error`}>{error}</FieldError>
    </div>
  );
}
