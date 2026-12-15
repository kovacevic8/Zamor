"use client";

import { useState } from "react";
import { Button, Card, ErrorMessage, Input, RatingGroup, Spinner, TextArea, focusChoiceGroup } from "@/components/ui";
import {
  NOTE_MAX_CHARS,
  CHECKIN_SCALE_NOTE,
  NO_BASELINE_YET,
  SCALE_MAX,
  SCALE_MIN,
  SLEEP_HOURS_HINT,
  SLEEP_HOURS_INVALID,
  SLEEP_HOURS_LABEL,
  SLEEP_HOURS_MAX,
  SLEEP_HOURS_MIN,
  SLEEP_HOURS_STEP,
  WELLNESS_METRICS,
  describeCheckinValues,
  describeComparison,
  describeSleepSummary,
  describeVsUsual,
  formatCheckinValues,
  parseSleepHours,
  scaleHint,
} from "@/lib/phase3/copy";
import { useSaveCheckin, useWellness } from "@/lib/phase3/hooks";
import type { WellnessCheckin, WellnessMetric, WellnessUpsertRequest } from "@/lib/phase3/types";

type CheckinCardProps = {
  /** Today's date (`YYYY-MM-DD`, device timezone); null until the client knows it. */
  date: string | null;
};

export const CHECKIN_HEADING = "How are you feeling today?";
export const SAVE_CHECKIN_LABEL = "Save check-in";
export const SAVED_LABEL = "Saved";
export const EDIT_CHECKIN_LABEL = "Edit";
export const TODAYS_CHECKIN_PREFIX = "Today's check-in:";
export const CHECKIN_NOTE_LABEL = "Note";
export const CHECKIN_INCOMPLETE_MESSAGE = "Rate all four to save.";

type RatingForm = Record<WellnessMetric, number | null> & { note: string; sleepHours: string };

const EMPTY_FORM: RatingForm = { sleep_quality: null, fatigue: null, stress: null, soreness: null, note: "", sleepHours: "" };

function formFrom(checkin: WellnessCheckin): RatingForm {
  return {
    sleep_quality: checkin.sleep_quality,
    fatigue: checkin.fatigue,
    stress: checkin.stress,
    soreness: checkin.soreness,
    note: checkin.note ?? "",
    sleepHours: typeof checkin.sleep_hours === "number" ? String(checkin.sleep_hours) : "",
  };
}

/** The request body when every rating is set and the hours (optional) are valid, else null. */
export function completeForm(form: RatingForm): WellnessUpsertRequest | null {
  const { sleep_quality, fatigue, stress, soreness } = form;
  if (sleep_quality === null || fatigue === null || stress === null || soreness === null) return null;
  const sleep_hours = parseSleepHours(form.sleepHours);
  if (sleep_hours === undefined) return null;
  const note = form.note.trim();
  return { sleep_quality, fatigue, stress, soreness, sleep_hours, note: note.length > 0 ? note : null };
}

/**
 * The daily wellness check-in on Today (docs/ROADMAP.md Phase 3): four 1-7 ratings, optional
 * hours slept (0 to 16 in half hours, the athlete's own number, no target) and an optional note, saved with `PUT /wellness/{date}`. Each row labels its own ends ("1 very poor ·
 * 7 very good" for sleep, "1 none · 7 extreme" for the others). After saving, the card collapses
 * to the four labelled numbers ("Sleep 5 · Fatigue 3 · …") with the scale under them, and says how each compares with the athlete's own 28-day usual, exactly as the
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
  const [hoursInvalid, setHoursInvalid] = useState(false);

  const stored = data?.items.find((item) => item.date === date) ?? null;
  const existing = saved ?? stored;
  const showForm = existing === null || editing;

  function startEditing() {
    setForm(existing ? formFrom(existing) : EMPTY_FORM);
    setJustSaved(false);
    setIncomplete(false);
    setHoursInvalid(false);
    setEditing(true);
  }

  async function handleSave() {
    if (!date) return;
    const body = completeForm(form);
    if (!body) {
      const missing = WELLNESS_METRICS.find((metric) => form[metric.key] === null);
      if (missing) {
        setIncomplete(true);
        focusChoiceGroup(`checkin-${missing.key}`);
      } else {
        setHoursInvalid(true);
        document.getElementById("checkin-sleep-hours")?.focus();
      }
      return;
    }
    setHoursInvalid(false);
    setIncomplete(false);
    const result = await saveCheckin(date, body);
    if (!result) return;
    setSaved(result);
    setJustSaved(true);
    setEditing(false);
    reload();
  }

  // The API's own comparison words; `vs_usual` only for a response without `comparison`.
  const usual = existing ? describeComparison(existing.comparison) ?? describeVsUsual(existing.vs_usual) : null;
  const sleepLine = existing ? describeSleepSummary(existing.sleep) : null;

  return (
    <Card as="section" aria-labelledby="checkin-heading" className="flex flex-col gap-3" data-testid="checkin-card">
      <h2 id="checkin-heading" className="text-lg font-bold">
        {CHECKIN_HEADING}
      </h2>

      {date === null || (loading && existing === null) ? (
        <div className="flex justify-center py-2">
          <Spinner label="Fetching today's check-in" />
        </div>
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
          <p className="text-xs text-muted" data-testid="checkin-scale">
            {CHECKIN_SCALE_NOTE}
          </p>
          <p role="status" className="text-sm text-muted" data-testid="checkin-usual">
            {justSaved ? <span className="font-semibold text-foreground">{SAVED_LABEL}. </span> : null}
            {usual ?? NO_BASELINE_YET}
          </p>
          {sleepLine ? (
            <p className="text-sm text-muted" data-testid="checkin-sleep">
              {sleepLine}
            </p>
          ) : null}
        </div>
      ) : null}

      {date !== null && (!loading || existing !== null) && showForm ? (
        <form
          noValidate
          className="flex flex-col gap-4"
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
              hint={scaleHint(metric)}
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
          <Input
            id="checkin-sleep-hours"
            name="sleep_hours"
            type="number"
            inputMode="decimal"
            label={SLEEP_HOURS_LABEL}
            optional
            hint={SLEEP_HOURS_HINT}
            min={SLEEP_HOURS_MIN}
            max={SLEEP_HOURS_MAX}
            step={SLEEP_HOURS_STEP}
            value={form.sleepHours}
            disabled={saving}
            error={hoursInvalid ? SLEEP_HOURS_INVALID : undefined}
            onChange={(event) => {
              setHoursInvalid(false);
              setForm((current) => ({ ...current, sleepHours: event.target.value }));
            }}
          />
          <TextArea
            id="checkin-note"
            name="note"
            label={CHECKIN_NOTE_LABEL}
            optional
            rows={2}
            maxLength={NOTE_MAX_CHARS}
            value={form.note}
            disabled={saving}
            onChange={(event) => setForm((current) => ({ ...current, note: event.target.value }))}
            className="min-h-16"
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
