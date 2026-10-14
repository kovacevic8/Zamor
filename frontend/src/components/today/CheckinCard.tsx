"use client";

import { useState } from "react";
import { Button, Card, ErrorMessage, RatingGroup, Skeleton, SkeletonGroup, TextArea, focusChoiceGroup } from "@/components/ui";
import {
  NOTE_MAX_CHARS,
  NO_BASELINE_YET,
  SCALE_HINT,
  SCALE_MAX,
  SCALE_MIN,
  WELLNESS_METRICS,
  describeCheckinValues,
  describeVsUsual,
  formatCheckinValues,
} from "@/lib/phase3/copy";
import { useSaveCheckin, useWellness } from "@/lib/phase3/hooks";
import type { WellnessCheckin, WellnessMetric, WellnessUpsertRequest } from "@/lib/phase3/types";

type CheckinCardProps = {
  /** Today's date (`YYYY-MM-DD`, device timezone); null until the client knows it. */
  date: string | null;
};

export const CHECKIN_HEADING = "How are you feeling today?";
export const CHECKIN_INTRO = "Four quick ratings, compared only with your own usual.";
export const SAVE_CHECKIN_LABEL = "Save check-in";
export const SAVED_LABEL = "Saved";
export const EDIT_CHECKIN_LABEL = "Edit";
export const TODAYS_CHECKIN_PREFIX = "Today's check-in:";
export const CHECKIN_NOTE_LABEL = "Note";
export const CHECKIN_INCOMPLETE_MESSAGE = "Rate all four to save.";

type RatingForm = Record<WellnessMetric, number | null> & { note: string };

const EMPTY_FORM: RatingForm = { sleep_quality: null, fatigue: null, stress: null, soreness: null, note: "" };

function formFrom(checkin: WellnessCheckin): RatingForm {
  return {
    sleep_quality: checkin.sleep_quality,
    fatigue: checkin.fatigue,
    stress: checkin.stress,
    soreness: checkin.soreness,
    note: checkin.note ?? "",
  };
}

/** The request body when every rating is set, else null. */
export function completeForm(form: RatingForm): WellnessUpsertRequest | null {
  const { sleep_quality, fatigue, stress, soreness } = form;
  if (sleep_quality === null || fatigue === null || stress === null || soreness === null) return null;
  const note = form.note.trim();
  return { sleep_quality, fatigue, stress, soreness, note: note.length > 0 ? note : null };
}

/**
 * The daily wellness check-in on Today (docs/ROADMAP.md Phase 3): four 1-7 ratings and an
 * optional note, saved with `PUT /wellness/{date}`. After saving, the card collapses to the
 * four numbers and says how each compares with the athlete's own 28-day usual, exactly as the
 * API describes it ("about / above / below your usual"); nothing is scored or advised.
 */
export function CheckinCard({ date }: CheckinCardProps) {
  const range = date ? { start: date, end: date } : null;
  const { data, loading, error, reload } = useWellness(range);
  const { saveCheckin, saving, error: saveError } = useSaveCheckin();
  const [saved, setSaved] = useState<WellnessCheckin | null>(null);
  const [justSaved, setJustSaved] = useState(false);
  const [editing, setEditing] = useState(false);
  const [form, setForm] = useState<RatingForm>(EMPTY_FORM);
  const [incomplete, setIncomplete] = useState(false);

  const stored = data?.items.find((item) => item.date === date) ?? null;
  const existing = saved ?? stored;
  const showForm = existing === null || editing;

  function startEditing() {
    setForm(existing ? formFrom(existing) : EMPTY_FORM);
    setJustSaved(false);
    setIncomplete(false);
    setEditing(true);
  }

  async function handleSave() {
    if (!date) return;
    const body = completeForm(form);
    if (!body) {
      setIncomplete(true);
      const missing = WELLNESS_METRICS.find((metric) => form[metric.key] === null);
      if (missing) focusChoiceGroup(`checkin-${missing.key}`);
      return;
    }
    setIncomplete(false);
    const result = await saveCheckin(date, body);
    if (!result) return;
    setSaved(result);
    setJustSaved(true);
    setEditing(false);
    reload();
  }

  const usual = existing ? describeVsUsual(existing.vs_usual) : null;

  return (
    <Card as="section" aria-labelledby="checkin-heading" className="flex flex-col gap-3" data-testid="checkin-card">
      <div className="flex flex-col gap-0.5">
        <h2 id="checkin-heading" className="text-lg leading-snug font-bold tracking-tight">
          {CHECKIN_HEADING}
        </h2>
        {showForm ? (
          <p className="text-sm text-muted">
            {CHECKIN_INTRO} <span aria-hidden="true" className="whitespace-nowrap">{SCALE_HINT}.</span>
          </p>
        ) : null}
      </div>

      {date === null || (loading && existing === null) ? (
        <SkeletonGroup label="Fetching today's check-in">
          {[0, 1].map((row) => (
            <span key={row} aria-hidden="true" className="flex flex-col gap-1.5">
              <Skeleton className="h-3.5 w-24" />
              <Skeleton className="h-11 w-full" />
            </span>
          ))}
        </SkeletonGroup>
      ) : null}

      {error ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <ErrorMessage className="flex-1">{error}</ErrorMessage>
          <Button variant="secondary" className="text-sm" onClick={reload}>
            Try again
          </Button>
        </div>
      ) : null}

      {date !== null && !loading && !showForm && existing ? (
        <div className="flex flex-col gap-2" data-testid="checkin-collapsed">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm">
              <span className="font-medium">{TODAYS_CHECKIN_PREFIX}</span>{" "}
              <span className="font-bold tabular-nums" aria-hidden="true">
                {formatCheckinValues(existing)}
              </span>
              <span className="sr-only">{describeCheckinValues(existing)}</span>
            </p>
            <Button variant="ghost" className="px-3 text-sm" onClick={startEditing}>
              {EDIT_CHECKIN_LABEL}
            </Button>
          </div>
          <p role="status" className="text-sm text-muted" data-testid="checkin-usual">
            {justSaved ? <span className="font-semibold text-foreground">{SAVED_LABEL}. </span> : null}
            {usual ?? NO_BASELINE_YET}
          </p>
        </div>
      ) : null}

      {date !== null && (!loading || existing !== null) && showForm ? (
        <form
          noValidate
          className="flex flex-col gap-3.5"
          onSubmit={(event) => {
            event.preventDefault();
            void handleSave();
          }}
        >
          {WELLNESS_METRICS.map((metric) => (
            <RatingGroup
              key={metric.key}
              idPrefix={`checkin-${metric.key}`}
              label={metric.label}
              hint={SCALE_HINT}
              hintVisuallyHidden
              variant="segmented"
              min={SCALE_MIN}
              max={SCALE_MAX}
              value={form[metric.key]}
              disabled={saving}
              onChange={(value) => {
                setIncomplete(false);
                setForm((current) => ({ ...current, [metric.key]: value }));
              }}
            />
          ))}
          <TextArea
            id="checkin-note"
            name="note"
            label={CHECKIN_NOTE_LABEL}
            optional
            rows={1}
            maxLength={NOTE_MAX_CHARS}
            value={form.note}
            disabled={saving}
            onChange={(event) => setForm((current) => ({ ...current, note: event.target.value }))}
            className="min-h-11"
          />
          {incomplete ? (
            <p role="alert" className="text-sm text-muted">
              {CHECKIN_INCOMPLETE_MESSAGE}
            </p>
          ) : null}
          {saveError ? <ErrorMessage>{saveError}</ErrorMessage> : null}
          <div className="flex flex-wrap gap-2">
            <Button type="submit" loading={saving} className="flex-1">
              {SAVE_CHECKIN_LABEL}
            </Button>
            {existing ? (
              <Button variant="secondary" disabled={saving} onClick={() => setEditing(false)}>
                Cancel
              </Button>
            ) : null}
          </div>
        </form>
      ) : null}
    </Card>
  );
}
