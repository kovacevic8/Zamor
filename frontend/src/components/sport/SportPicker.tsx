"use client";

import { FieldError, Select } from "@/components/ui";
import type { Sport } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { SPORT_OPTIONS } from "@/lib/labels";
import {
  MAX_SECONDARY_SPORTS,
  PRIMARY_SPORT_LABEL,
  PRIMARY_SPORT_PLACEHOLDER,
  SECONDARY_SPORTS_HINT,
  SECONDARY_SPORTS_LABEL,
} from "@/lib/sport/copy";
import { toggleSport } from "@/lib/sport/sportsForm";

export const PRIMARY_SPORT_FIELD = "primary_sport";
export const SECONDARY_SPORTS_FIELD = "secondary_sports";

/** The first `<option>`: no sport is chosen until the athlete picks one (the API has no default). */
const PRIMARY_OPTIONS = [{ value: "", label: PRIMARY_SPORT_PLACEHOLDER }, ...SPORT_OPTIONS];

type SportPickerProps = {
  idPrefix: string;
  /** The main sport, "" while none is chosen. */
  primary: Sport | "";
  /** The other sports, in the athlete's order. */
  secondary: readonly Sport[];
  onPrimaryChange: (sport: Sport | "") => void;
  onSecondaryChange: (sports: Sport[]) => void;
  errors?: { primary_sport?: string; secondary_sports?: string };
  disabled?: boolean;
  /** Signup shows the hand field after the sports; /you has its own heading. */
  className?: string;
};

/**
 * Main sport (required, one `<select>`) and other sports (optional, up to `MAX_SECONDARY_SPORTS`
 * native checkboxes styled as chips, so keyboard and screen readers get the real controls). The
 * main sport's chip is disabled: the API refuses a list containing it (`422 sports_conflict`),
 * and changing the main sport drops it from the list here. Both fields keep their API names, so
 * a form can read them with `FormData` (`getAll(SECONDARY_SPORTS_FIELD)`).
 */
export function SportPicker({ idPrefix, primary, secondary, onPrimaryChange, onSecondaryChange, errors = {}, disabled = false, className }: SportPickerProps) {
  const secondaryErrorId = `${idPrefix}-secondary-sports-error`;
  const secondaryHintId = `${idPrefix}-secondary-sports-hint`;
  const full = secondary.length >= MAX_SECONDARY_SPORTS;

  function choosePrimary(value: string) {
    const next = value === "" ? "" : (value as Sport);
    onPrimaryChange(next);
    if (next !== "" && secondary.includes(next)) onSecondaryChange(secondary.filter((sport) => sport !== next));
  }

  return (
    <div className={cn("flex flex-col gap-5", className)}>
      <Select
        id={`${idPrefix}-primary-sport`}
        name={PRIMARY_SPORT_FIELD}
        label={PRIMARY_SPORT_LABEL}
        options={PRIMARY_OPTIONS}
        value={primary}
        required
        disabled={disabled}
        onChange={(event) => choosePrimary(event.target.value)}
        error={errors.primary_sport}
      />
      <fieldset className="flex flex-col gap-1" disabled={disabled} data-testid={`${idPrefix}-secondary-sports`}>
        <legend className="text-sm font-medium">
          {SECONDARY_SPORTS_LABEL} <span className="font-normal text-muted">(optional)</span>
        </legend>
        <p id={secondaryHintId} className="text-sm text-muted">
          {SECONDARY_SPORTS_HINT}
        </p>
        <div
          role="group"
          aria-label={SECONDARY_SPORTS_LABEL}
          aria-describedby={errors.secondary_sports ? `${secondaryHintId} ${secondaryErrorId}` : secondaryHintId}
          className="mt-1 flex flex-wrap gap-2"
        >
          {SPORT_OPTIONS.map((option) => {
            const checked = secondary.includes(option.value);
            const isPrimary = option.value === primary;
            const chipDisabled = disabled || isPrimary || (full && !checked);
            return (
              <label
                key={option.value}
                className={cn(
                  "inline-flex min-h-11 items-center gap-2 rounded-full border border-border bg-surface px-4 text-sm",
                  "has-checked:border-primary has-checked:bg-primary-soft has-checked:font-semibold",
                  chipDisabled ? "text-muted opacity-70" : "cursor-pointer",
                )}
              >
                <input
                  type="checkbox"
                  name={SECONDARY_SPORTS_FIELD}
                  value={option.value}
                  checked={checked}
                  disabled={chipDisabled}
                  onChange={() => onSecondaryChange(toggleSport(secondary, option.value))}
                  className="h-4 w-4 accent-primary"
                />
                {option.label}
                {isPrimary ? <span className="sr-only">{" (your main sport)"}</span> : null}
              </label>
            );
          })}
        </div>
        <FieldError id={secondaryErrorId}>{errors.secondary_sports}</FieldError>
      </fieldset>
    </div>
  );
}
