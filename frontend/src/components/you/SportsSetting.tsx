"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { useOptionalAthlete, useRefreshAthlete } from "@/components/layout/AthleteProvider";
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
import { sameSports, validateSports, type SportsErrors } from "@/lib/sport/sportsForm";

/**
 * "Your sports" on /you (Phase 7): the main sport and the other sports, saved together with one
 * `PATCH /auth/profile {primary_sport, secondary_sports}` (both in one request, so swapping them
 * never trips the server's `sports_conflict`). On success `GET /auth/me` is refreshed, which
 * switches the sport-specific screens on or off through `capabilities`. A `422 sports_conflict`
 * is shown as the plain sentence on the list; nothing else changes.
 */
export function SportsSetting() {
  const athlete = useOptionalAthlete();
  const refresh = useRefreshAthlete();
  const save = useMutation(updateProfile, SPORTS_SAVE_ERROR, (status, code) => (status === 422 && code === "sports_conflict" ? SPORTS_CONFLICT_MESSAGE : null));
  const [primary, setPrimary] = useState<Sport | "">("");
  const [secondary, setSecondary] = useState<Sport[]>([]);
  const [errors, setErrors] = useState<SportsErrors>({});
  const [notice, setNotice] = useState<string | null>(null);
  const noticeRef = useRef<HTMLParagraphElement>(null);
  // The stored sports last copied into the form; a profile refresh with new values re-fills it.
  const [seeded, setSeeded] = useState<string | null>(null);

  const storedKey = athlete ? JSON.stringify([athlete.primary_sport, athlete.secondary_sports]) : null;
  useEffect(() => {
    if (!athlete || storedKey === seeded) return;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- copies the loaded profile into the form once per change
    setPrimary(athlete.primary_sport);
    setSecondary([...athlete.secondary_sports]);
    setSeeded(storedKey);
  }, [athlete, storedKey, seeded]);

  useEffect(() => {
    if (notice) noticeRef.current?.focus();
  }, [notice]);

  const unchanged = athlete !== null && primary === athlete.primary_sport && sameSports(secondary, athlete.secondary_sports);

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
    const result = await save.run({ primary_sport: checked.values.primary_sport, secondary_sports: checked.values.secondary_sports });
    if (result === null) return;
    refresh();
    setNotice(SPORTS_SAVED);
  }

  if (!athlete) return null;

  return (
    <section aria-labelledby="sports-heading" className="flex flex-col gap-2" data-testid="sports-setting">
      <h2 id="sports-heading" className="text-lg font-bold">
        {SPORTS_HEADING}
      </h2>
      <p className="text-sm text-muted">{SPORTS_NOTE}</p>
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
          errors={{ primary_sport: errors.primary_sport, secondary_sports: errors.secondary_sports ?? (save.code === "sports_conflict" ? save.error ?? undefined : undefined) }}
          disabled={save.busy}
        />
        {save.error && save.code !== "sports_conflict" ? <ErrorMessage>{save.error}</ErrorMessage> : null}
        {notice ? (
          <p ref={noticeRef} tabIndex={-1} role="status" className="rounded-lg border border-border bg-primary-soft px-4 py-3 text-sm" data-testid="sports-notice">
            {notice}
          </p>
        ) : null}
        <div>
          <Button type="submit" loading={save.busy}>
            {SPORTS_SAVE}
          </Button>
        </div>
      </form>
    </section>
  );
}
