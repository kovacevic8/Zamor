"use client";

import { useState } from "react";
import { Button, Card, ErrorMessage } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { patchSession } from "@/lib/api/endpoints";
import {
  CONDITIONS_HEADING,
  CONDITIONS_NOTE,
  CONDITIONS_SAVE_ERROR,
  NO_CONDITIONS_MESSAGE,
} from "@/lib/tennis/copy";
import { weatherChips, weatherDiff, type Weather } from "@/lib/tennis/weather";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { WeatherChipList, WeatherFields } from "./WeatherFields";

type WeatherCardProps = {
  sessionId: string;
  weather: Weather;
  /** Re-fetches the session (and its corrections) after a change. */
  onChanged: () => Promise<unknown> | void;
};

/**
 * The session's conditions on the detail screen: chips, and "Edit conditions" with the same
 * chips as the review. Saved through `PATCH /sessions/{id}` (one correction per changed field);
 * context only, the estimate does not change.
 */
export function WeatherCard({ sessionId, weather, onChanged }: WeatherCardProps) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [draft, setDraft] = useState<Weather | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const chips = weatherChips(weather);

  async function save() {
    if (!draft) return;
    const patch = weatherDiff(weather, draft);
    if (Object.keys(patch).length === 0) {
      setDraft(null);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await patchSession(sessionId, patch);
    } catch (cause) {
      setSaving(false);
      if (redirectIfUnauthorized(cause)) return;
      setError(isApiError(cause) ? cause.message : CONDITIONS_SAVE_ERROR);
      return;
    }
    await onChanged();
    setSaving(false);
    setDraft(null);
  }

  return (
    <Card as="section" aria-labelledby="session-conditions-heading" className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <h2 id="session-conditions-heading" className="text-lg font-semibold">
          {CONDITIONS_HEADING}
        </h2>
        <Button
          variant={draft ? "ghost" : "secondary"}
          className="px-3 text-sm"
          aria-pressed={Boolean(draft)}
          onClick={() => {
            setError(null);
            setDraft(draft ? null : weather);
          }}
        >
          {draft ? "Cancel edit" : "Edit conditions"}
        </Button>
      </div>
      <p className="text-sm text-muted">{CONDITIONS_NOTE}</p>
      {draft ? (
        <>
          <WeatherFields idPrefix="detail-weather" value={draft} onChange={setDraft} disabled={saving} />
          {error ? <ErrorMessage>{error}</ErrorMessage> : null}
          <Button fullWidth loading={saving} onClick={() => void save()}>
            Save conditions
          </Button>
        </>
      ) : chips.length > 0 ? (
        <WeatherChipList chips={chips} label={CONDITIONS_HEADING} />
      ) : (
        <p className="text-sm text-muted">{NO_CONDITIONS_MESSAGE}</p>
      )}
    </Card>
  );
}
