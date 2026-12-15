"use client";

import { RatingGroup } from "@/components/ui";
import { LIMITS, parseNumberInput } from "@/lib/session/activityForm";
import { EFFORT_ANCHORS, EFFORT_SCALE_MAX, EFFORT_SCALE_MIN, EFFORT_UNSELECTED_FOCUS } from "@/lib/session/effort";

/** The question on every activity of the review and behind "Add effort" on a saved session. */
export const EFFORT_LABEL = "How hard was it?";
/** The chips run over the whole stored scale, 0 to 10, with the verbal anchors (`lib/session/effort.ts`). */
export const EFFORT_MIN = EFFORT_SCALE_MIN;
export const EFFORT_MAX = EFFORT_SCALE_MAX;
/** The quiet action on a saved activity that has no rating. */
export const ADD_EFFORT_LABEL = "Add effort";

/** "Rated 7.5": a stored rating that is not one of the chips (a half value). */
export function effortRatedText(rpe: number): string {
  return `Rated ${String(rpe)}`;
}

/** The rating as a number when the field holds one inside the RPE range, else null. */
export function effortNumber(rpe: string): number | null {
  const parsed = parseNumberInput(rpe);
  if (parsed.kind !== "number") return null;
  return parsed.value >= LIMITS.rpe.min && parsed.value <= LIMITS.rpe.max ? parsed.value : null;
}

/** The chip that is selected: only a whole rating from 0 to 10. */
export function effortChip(rpe: string): number | null {
  const value = effortNumber(rpe);
  return value !== null && Number.isInteger(value) && value >= EFFORT_MIN && value <= EFFORT_MAX ? value : null;
}

/**
 * An activity that is asked for a rating: none given and no intensity word stated either. The
 * engine then takes the session's effort rating, or moderate effort when that is missing too
 * (docs/LOAD_MODEL.md: activity intensity, then activity RPE, then session RPE, then moderate).
 */
export function needsEffort(form: { rpe: string; intensity: string }): boolean {
  return form.rpe.trim() === "" && form.intensity === "";
}

/** The line above Save. With a session rating the missing ones follow it; without, they are taken as moderate. */
export function effortMissingMessage(count: number, sessionRated: boolean): string {
  const lead = count === 1 ? "1 activity has no effort rating." : `${String(count)} activities have no effort rating.`;
  if (sessionRated) return `${lead} ${count === 1 ? "It is" : "They are"} estimated from the session's effort rating.`;
  return `${lead} ${count === 1 ? "It is" : "They are"} estimated as moderate effort.`;
}

/** "Rate them" (or "Rate it"): moves focus to the first activity without a rating. */
export function rateMissingLabel(count: number): string {
  return count === 1 ? "Rate it" : "Rate them";
}

/** "Use 7 for all": fills the session's effort rating into the activities that have none. */
export function sessionEffortForAllLabel(sessionRpe: number): string {
  return `Use ${String(sessionRpe)} for all`;
}

type ActivityEffortProps = {
  /** Prefix of the group's element ids; `focusChoiceGroup(idPrefix)` moves focus into it. */
  idPrefix: string;
  /** The activity's `rpe` as the form holds it ("" when not given). */
  rpe: string;
  /** Called with the chosen rating (0 to 10). */
  onChange: (rpe: number) => void;
  disabled?: boolean;
  className?: string;
};

/**
 * "How hard was it?" for one activity: a 0 to 10 radio group with the verbal anchors of the
 * effort scale (0 Rest … 10 Maximal). A whole rating is the selected chip; a half value the
 * parser read is printed beside the group with nothing selected, and choosing a chip replaces
 * it. Half values stay reachable through the RPE number field.
 */
export function ActivityEffort({ idPrefix, rpe, onChange, disabled = false, className }: ActivityEffortProps) {
  const stored = effortNumber(rpe);
  const chip = effortChip(rpe);
  return (
    <div className={className} data-testid={`${idPrefix}-effort`}>
      <RatingGroup label={EFFORT_LABEL} anchors={EFFORT_ANCHORS} min={EFFORT_MIN} max={EFFORT_MAX} value={chip} unselectedFocus={EFFORT_UNSELECTED_FOCUS} onChange={onChange} disabled={disabled} idPrefix={idPrefix} />
      {stored !== null && chip === null ? (
        <p className="mt-1 text-xs text-muted" data-testid={`${idPrefix}-stored`}>
          {effortRatedText(stored)}
        </p>
      ) : null}
    </div>
  );
}
