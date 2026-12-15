"use client";

import { useId, useState } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { Button, Chip, Input, Select } from "@/components/ui";
import { ACTIVITY_KIND_OPTIONS, INTENSITY_OPTIONS, SIDE_OPTIONS, humanize } from "@/lib/labels";
import type { ActivityForm, ActivityFormErrors, ActivityFormField } from "@/lib/session/activityForm";
import { LIMITS } from "@/lib/session/activityForm";
import { DISTANCE_LABEL, DISTANCE_MAX_KM } from "@/lib/session/context";
import { EFFORT_ANCHOR_LEGEND } from "@/lib/session/effort";

const MORE_FIELDS = ["sets", "reps", "load_kg", "count", "count_unit", "side"] as const;

const SIDE_SELECT_OPTIONS = [{ value: "", label: "Not set" }, ...SIDE_OPTIONS];

type ActivityFieldsProps = {
  /** Prefix for element ids so several cards can live on one page. */
  idPrefix: string;
  form: ActivityForm;
  errors: ActivityFormErrors;
  onChange: (patch: Partial<ActivityForm>) => void;
  /**
   * Whether a distance can be entered (default yes). Off where the save path cannot carry it
   * (a plan, accepting a planned session), so nothing typed is dropped silently.
   */
  distance?: boolean;
};

/** The element id of a field inside `ActivityFields`, for focusing it from outside. */
export function activityFieldId(idPrefix: string, field: ActivityFormField): string {
  return `${idPrefix}-${field}`;
}

/** The fields behind the "More" disclosure, which opens itself when one of them is focused. */
export const MORE_FIELD_SET: ReadonlySet<ActivityFormField> = new Set(MORE_FIELDS);

/**
 * Every editable field of one activity (review and detail edit share this). The less common
 * quantities (sets, reps, weight, count, side) sit behind a disclosure that opens itself when
 * any of them has a value or an error.
 */
/** The "Counted as" hint: serves lead for athletes with serve counts (Phase 7), throws otherwise. */
export const COUNT_UNIT_HINT_SERVES = "e.g. serves";
export const COUNT_UNIT_HINT_GENERIC = "e.g. throws, jumps, shots";

export function ActivityFields({ idPrefix, form, errors, onChange, distance = true }: ActivityFieldsProps) {
  const intensityLabelId = useId();
  const countUnitHint = useAthleteCapabilities().serve_counts ? COUNT_UNIT_HINT_SERVES : COUNT_UNIT_HINT_GENERIC;
  const moreHasValue = MORE_FIELDS.some((field) => form[field] !== "") || form.kind === "strength";
  const moreHasError = MORE_FIELDS.some((field) => Boolean(errors[field]));
  const [moreOpen, setMoreOpen] = useState(moreHasValue);
  // Open the disclosure when an error appears inside it (state adjusted during render, no effect).
  const [seenError, setSeenError] = useState(moreHasError);
  if (moreHasError !== seenError) {
    setSeenError(moreHasError);
    if (moreHasError) setMoreOpen(true);
  }

  const id = (field: string) => `${idPrefix}-${field}`;

  return (
    <div className="flex flex-col gap-4">
      <Input
        id={id("name_raw")}
        name="name_raw"
        label="Activity name"
        value={form.name_raw}
        maxLength={LIMITS.name_raw}
        onChange={(event) => onChange({ name_raw: event.target.value })}
        error={errors.name_raw}
      />

      {form.canonical_id ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-chip bg-surface-muted px-3 py-2 text-sm">
          <span>
            Matched to <strong>{humanize(form.canonical_id)}</strong>
          </span>
          <Button
            variant="ghost"
            className="px-2 text-sm"
            onClick={() => onChange({ canonical_id: null })}
          >
            Not this? Remove match
          </Button>
        </div>
      ) : null}

      <Select
        id={id("kind")}
        name="kind"
        label="Type"
        options={ACTIVITY_KIND_OPTIONS}
        value={form.kind}
        onChange={(event) => onChange({ kind: event.target.value as ActivityForm["kind"] })}
      />

      <div className="grid grid-cols-2 gap-3">
        <Input
          id={id("duration_min")}
          name="duration_min"
          label="Duration (min)"
          type="number"
          inputMode="decimal"
          min={0}
          max={LIMITS.duration_min.max}
          step="any"
          optional
          value={form.duration_min}
          onChange={(event) => onChange({ duration_min: event.target.value })}
          error={errors.duration_min}
        />
        <Input
          id={id("rpe")}
          name="rpe"
          label="RPE (0-10)"
          hint={EFFORT_ANCHOR_LEGEND}
          type="number"
          inputMode="decimal"
          min={LIMITS.rpe.min}
          max={LIMITS.rpe.max}
          step={0.5}
          optional
          value={form.rpe}
          onChange={(event) => onChange({ rpe: event.target.value })}
          error={errors.rpe}
        />
      </div>

      {/* A distance is offered on everything but strength work; one already entered always shows. */}
      {distance && (form.kind !== "strength" || form.distance_km !== "" || errors.distance_km) ? (
        <Input
          id={id("distance_km")}
          name="distance_km"
          label={DISTANCE_LABEL}
          type="number"
          inputMode="decimal"
          min={0}
          max={DISTANCE_MAX_KM}
          step="any"
          optional
          value={form.distance_km}
          onChange={(event) => onChange({ distance_km: event.target.value })}
          error={errors.distance_km}
        />
      ) : null}

      <div>
        <span id={intensityLabelId} className="block text-sm font-medium">
          Intensity <span className="font-normal text-muted">(optional)</span>
        </span>
        <div role="group" aria-labelledby={intensityLabelId} id={id("intensity")} className="mt-1 flex flex-wrap gap-2">
          {INTENSITY_OPTIONS.map((option) => (
            <Chip
              key={option.value}
              selected={form.intensity === option.value}
              onClick={() =>
                onChange({ intensity: form.intensity === option.value ? "" : option.value })
              }
            >
              {option.label}
            </Chip>
          ))}
        </div>
      </div>

      <details
        open={moreOpen}
        onToggle={(event) => setMoreOpen(event.currentTarget.open)}
        className="rounded-chip border border-border"
        data-testid="more-fields"
      >
        <summary className="flex min-h-11 cursor-pointer items-center px-3 text-sm font-medium">
          More: sets, reps, weight, count, side
        </summary>
        <div className="grid grid-cols-2 gap-3 px-3 pb-3">
          <Input
            id={id("sets")}
            name="sets"
            label="Sets"
            type="number"
            inputMode="numeric"
            min={LIMITS.sets.min}
            max={LIMITS.sets.max}
            step={1}
            optional
            value={form.sets}
            onChange={(event) => onChange({ sets: event.target.value })}
            error={errors.sets}
          />
          <Input
            id={id("reps")}
            name="reps"
            label="Reps"
            type="number"
            inputMode="numeric"
            min={LIMITS.reps.min}
            max={LIMITS.reps.max}
            step={1}
            optional
            value={form.reps}
            onChange={(event) => onChange({ reps: event.target.value })}
            error={errors.reps}
          />
          <Input
            id={id("load_kg")}
            name="load_kg"
            label="Weight lifted (kg)"
            type="number"
            inputMode="decimal"
            min={LIMITS.load_kg.min}
            max={LIMITS.load_kg.max}
            step="any"
            optional
            value={form.load_kg}
            onChange={(event) => onChange({ load_kg: event.target.value })}
            error={errors.load_kg}
          />
          <Input
            id={id("count")}
            name="count"
            label="Count"
            type="number"
            inputMode="numeric"
            min={LIMITS.count.min}
            max={LIMITS.count.max}
            step={1}
            optional
            value={form.count}
            onChange={(event) => onChange({ count: event.target.value })}
            error={errors.count}
          />
          <Input
            id={id("count_unit")}
            name="count_unit"
            label="Counted as"
            hint={countUnitHint}
            maxLength={LIMITS.count_unit}
            optional
            value={form.count_unit}
            onChange={(event) => onChange({ count_unit: event.target.value })}
            error={errors.count_unit}
          />
          <Select
            id={id("side")}
            name="side"
            label="Side"
            optional
            options={SIDE_SELECT_OPTIONS}
            value={form.side}
            onChange={(event) => onChange({ side: event.target.value as ActivityForm["side"] })}
          />
        </div>
      </details>
    </div>
  );
}
