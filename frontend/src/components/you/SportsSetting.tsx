"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  useOptionalAthlete,
  useRefreshAthlete,
} from "@/components/layout/AthleteProvider";
import { SportPicker } from "@/components/sport/SportPicker";
import { Button, ErrorMessage } from "@/components/ui";
import { updateProfile } from "@/lib/api/endpoints";
import type { Sport } from "@/lib/api/types";
import { useMutation } from "@/lib/phase3/hooks";
import {
  SPORTS_CONFLICT_MESSAGE,
  SPORTS_HEADING,
  SPORTS_NOTE,
  SPORTS_SAVE,
  SPORTS_SAVED,
  SPORTS_SAVE_ERROR,
  SPORTS_UNCHANGED,
} from "@/lib/sport/copy";
import {
  sameSports,
  validateSports,
  type SportsErrors,
} from "@/lib/sport/sportsForm";

/**
 * "Your sports" on /you (Phase 7): the main sport and the other sports, saved together with one
 * `PATCH /auth/profile {primary_sport, secondary_sports}` (both in one request, so swapping them
 * never trips the server's `sports_conflict`). On success `GET /auth/me` is refreshed, which
 * switches the sport-specific screens on or off through `capabilities`. A `422 sports_conflict`
 * is shown as the plain sentence on the list; nothing else changes.
 */
export function SportsSetting() {
  const athlete = useOptionalAthlete();
  // The notice lives here so it survives the form's remount after a save (the key changes).
  const [notice, setNotice] = useState<string | null>(null);
  const noticeRef = useRef<HTMLParagraphElement>(null);

  useEffect(() => {
    if (notice) noticeRef.current?.focus();
  }, [notice]);

  if (!athlete) return null;
  // Remounting on a change of the stored sports (after a save and refresh) re-fills the form.
  const storedKey = `${athlete.primary_sport}:${athlete.secondary_sports.join(",")}`;
  return (
    <section
      aria-labelledby="sports-heading"
      className="flex flex-col gap-2"
      data-testid="sports-setting"
    >
      <h2 id="sports-heading" className="text-lg font-bold">
        {SPORTS_HEADING}
      </h2>
      <p className="text-sm text-muted">{SPORTS_NOTE}</p>
      <SportsForm
        key={storedKey}
        stored={{
          primary_sport: athlete.primary_sport,
          secondary_sports: athlete.secondary_sports,
        }}
        onNotice={setNotice}
      />
      {notice ? (
        <p
          ref={noticeRef}
          tabIndex={-1}
          role="status"
          className="rounded-lg border border-border bg-primary-soft px-4 py-3 text-sm"
          data-testid="sports-notice"
        >
          {notice}
        </p>
      ) : null}
    </section>
  );
}

type Stored = { primary_sport: Sport; secondary_sports: readonly Sport[] };

type SportsFormProps = {
  stored: Stored;
  /** Sets (or clears, with null) the line under the form: saved, or nothing to save. */
  onNotice: (notice: string | null) => void;
};

function SportsForm({ stored, onNotice }: SportsFormProps) {
  const refresh = useRefreshAthlete();
  const save = useMutation(updateProfile, SPORTS_SAVE_ERROR, (status, code) =>
    status === 422 && code === "sports_conflict"
      ? SPORTS_CONFLICT_MESSAGE
      : null,
  );
  const [primary, setPrimary] = useState<Sport | "">(stored.primary_sport);
  const [secondary, setSecondary] = useState<Sport[]>([
    ...stored.secondary_sports,
  ]);
  const [errors, setErrors] = useState<SportsErrors>({});
  const setNotice = onNotice;

  const unchanged =
    primary === stored.primary_sport &&
    sameSports(secondary, stored.secondary_sports);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setNotice(null);
    const checked = validateSports(primary, secondary);
    if (!checked.ok) {
      setErrors(checked.errors);
      return;
    }
    setErrors({});
    if (unchanged) {
      setNotice(SPORTS_UNCHANGED);
      return;
    }
    const result = await save.run({
      primary_sport: checked.values.primary_sport,
      secondary_sports: checked.values.secondary_sports,
    });
    if (result === null) return;
    refresh();
    setNotice(SPORTS_SAVED);
  }

  return (
    <form
      noValidate
      onSubmit={(event) => void handleSubmit(event)}
      onChange={() => {
        setErrors({});
        setNotice(null);
        if (save.error) save.clearError();
      }}
      className="flex flex-col gap-4"
    >
      <SportPicker
        idPrefix="you"
        primary={primary}
        secondary={secondary}
        onPrimaryChange={setPrimary}
        onSecondaryChange={setSecondary}
        errors={{
          primary_sport: errors.primary_sport,
          secondary_sports:
            errors.secondary_sports ??
            (save.code === "sports_conflict"
              ? (save.error ?? undefined)
              : undefined),
        }}
        disabled={save.busy}
      />
      {save.error && save.code !== "sports_conflict" ? (
        <ErrorMessage>{save.error}</ErrorMessage>
      ) : null}
      <div>
        <Button type="submit" loading={save.busy}>
          {SPORTS_SAVE}
        </Button>
      </div>
    </form>
  );
}
