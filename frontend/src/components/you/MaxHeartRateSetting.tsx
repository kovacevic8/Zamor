"use client";

import { useState, type FormEvent } from "react";
import { useOptionalAthlete, useRefreshAthlete } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, Input } from "@/components/ui";
import { updateProfile } from "@/lib/api/endpoints";
import { useMutation } from "@/lib/phase3/hooks";

export const MAX_HEART_RATE_HEADING = "Maximum heart rate";
export const MAX_HEART_RATE_LABEL = "Beats per minute";
export const MAX_HEART_RATE_NOTE = "Entered by you. Used only to describe a session's average heart rate.";
export const MAX_HEART_RATE_ERROR = "Enter a whole number from 100 to 230.";
export const MAX_HEART_RATE_SAVE_ERROR = "Couldn't save your maximum heart rate. Please try again.";
export const MAX_HEART_RATE_SAVED = "Saved.";
export const MAX_HEART_RATE_CLEARED = "Cleared.";
export const MAX_HEART_RATE_MIN = 100;
export const MAX_HEART_RATE_MAX = 230;

/** The field as whole beats per minute in 100..230, or null when it is not one. */
export function parseMaxHeartRate(raw: string): number | null {
  const text = raw.trim();
  if (!/^[0-9]{3}$/.test(text)) return null;
  const value = Number(text);
  return value >= MAX_HEART_RATE_MIN && value <= MAX_HEART_RATE_MAX ? value : null;
}

/**
 * The athlete's own maximum heart rate on /you (`PATCH /auth/profile {max_heart_rate}`,
 * migration 0030): optional, 100 to 230, clearable. It is only the divisor of a session's
 * "average heart rate: N% of your entered maximum" line: no zone is drawn from it, it is in no
 * load number and no shared view. Renders nothing until the profile has loaded.
 */
export function MaxHeartRateSetting() {
  const athlete = useOptionalAthlete();
  const refresh = useRefreshAthlete();
  const save = useMutation(updateProfile, MAX_HEART_RATE_SAVE_ERROR);
  /** The field while the athlete types; null: show the stored value. */
  const [draft, setDraft] = useState<string | null>(null);
  const [fieldError, setFieldError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  if (!athlete) return null;
  const stored = athlete.max_heart_rate ?? null;
  const value = draft ?? (stored === null ? "" : String(stored));

  async function store(next: number | null) {
    setNotice(null);
    const result = await save.run({ max_heart_rate: next });
    if (result === null) return;
    setDraft(next === null ? "" : String(next));
    setNotice(next === null ? MAX_HEART_RATE_CLEARED : MAX_HEART_RATE_SAVED);
    refresh();
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    // An emptied field clears the stored value.
    if (value.trim() === "") {
      setFieldError(null);
      if (stored !== null) void store(null);
      return;
    }
    const parsed = parseMaxHeartRate(value);
    if (parsed === null) {
      setFieldError(MAX_HEART_RATE_ERROR);
      setNotice(null);
      return;
    }
    setFieldError(null);
    void store(parsed);
  }

  return (
    <section aria-labelledby="max-heart-rate-heading" className="flex flex-col gap-2" data-testid="max-heart-rate-setting">
      <h2 id="max-heart-rate-heading" className="text-lg font-bold">
        {MAX_HEART_RATE_HEADING}
      </h2>
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-2">
        <Input
          id="max-heart-rate"
          name="max_heart_rate"
          label={MAX_HEART_RATE_LABEL}
          hint={MAX_HEART_RATE_NOTE}
          type="number"
          inputMode="numeric"
          min={MAX_HEART_RATE_MIN}
          max={MAX_HEART_RATE_MAX}
          step={1}
          optional
          value={value}
          disabled={save.busy}
          onChange={(event) => {
            setDraft(event.target.value);
            setFieldError(null);
            setNotice(null);
          }}
          error={fieldError ?? undefined}
        />
        <div className="flex flex-wrap gap-2">
          <Button type="submit" variant="secondary" loading={save.busy}>
            Save
          </Button>
          {stored !== null ? (
            <Button
              variant="ghost"
              disabled={save.busy}
              onClick={() => {
                setFieldError(null);
                void store(null);
              }}
            >
              Clear
            </Button>
          ) : null}
        </div>
      </form>
      {save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
      {notice ? (
        <p role="status" className="text-sm text-muted">
          {notice}
        </p>
      ) : null}
    </section>
  );
}
