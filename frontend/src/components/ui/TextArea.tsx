import type { ComponentPropsWithRef, ReactNode } from "react";
import { cn } from "@/lib/cn";
import { FieldError } from "./FieldError";
import { Label } from "./Label";

export type TextAreaProps = Omit<ComponentPropsWithRef<"textarea">, "id"> & {
  id: string;
  label: ReactNode;
  /** Hide the label visually (it stays available to assistive tech). */
  labelHidden?: boolean;
  hint?: ReactNode;
  error?: ReactNode;
  optional?: boolean;
};

export function TextArea({
  id,
  label,
  labelHidden = false,
  hint,
  error,
  optional,
  rows = 4,
  className,
  ...rest
}: TextAreaProps) {
  const hintId = hint ? `${id}-hint` : undefined;
  const errorId = error ? `${id}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className="ui-field flex flex-col gap-1">
      <Label htmlFor={id} optional={optional} className={cn(labelHidden && "sr-only")}>
        {label}
      </Label>
      {hint ? (
        <p id={hintId} className="text-sm text-muted">
          {hint}
        </p>
      ) : null}
      <textarea
        id={id}
        rows={rows}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(
          "w-full rounded-button border bg-surface px-3 py-3 text-base leading-relaxed text-foreground",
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
