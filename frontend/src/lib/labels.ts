/**
 * Human labels for the backend enums. The value sets come from the generated schema
 * (`Record<Enum, string>` fails to compile when the backend adds or removes a member), only the
 * wording is local. Copy follows docs/SAFETY_AND_LANGUAGE.md: no medical, risk or load wording.
 */
import type {
  ActivityKind,
  Handedness,
  Intensity,
  ParsedActivity,
  SessionPatch,
  Side,
  Source,
  Sport,
  Surface,
  Units,
} from "@/lib/api/types";

export type Option<Value extends string> = { value: Value; label: string };

/** Order matters: tennis first because it is the default and the first supported sport. */
export const SPORT_LABELS: Record<Sport, string> = {
  tennis: "Tennis",
  running: "Running",
  strength: "Strength",
  soccer: "Soccer",
  basketball: "Basketball",
  swimming: "Swimming",
  baseball: "Baseball",
  golf: "Golf",
  other: "Other",
};

export const UNITS_LABELS: Record<Units, string> = {
  metric: "Metric (kg, km)",
  imperial: "Imperial (lb, mi)",
};

export const HANDEDNESS_LABELS: Record<Handedness, string> = {
  right: "Right",
  left: "Left",
};

export const ACTIVITY_KIND_LABELS: Record<ActivityKind, string> = {
  sport_drill: "Drill",
  match: "Match",
  strength: "Strength",
  conditioning: "Conditioning",
  mobility: "Mobility",
  recovery: "Recovery",
  other: "Other",
};

/** Athlete-facing effort words; the enum value stays the source of truth. */
export const INTENSITY_LABELS: Record<Intensity, string> = {
  very_low: "Very easy",
  low: "Easy",
  moderate: "Moderate",
  high: "Hard",
  very_high: "All out",
};

export const SURFACE_LABELS: Record<Surface, string> = {
  hard: "Hard",
  clay: "Clay",
  grass: "Grass",
  indoor_hard: "Indoor hard",
  carpet: "Carpet",
  other: "Other",
};

export const SIDE_LABELS: Record<Side, string> = {
  left: "Left",
  right: "Right",
  both: "Both",
};

/** Where an estimate came from (backend/app/schemas/common.py). Shown next to every estimate. */
export const SOURCE_LABELS: Record<Source, string> = {
  reported: "Reported by you",
  wearable: "From a wearable",
  video: "From video",
  ai_estimated: "Estimated by AI",
};

/**
 * Human names for the fields of an activity, keyed by the API field name (corrections rows,
 * form labels). Exhaustive over `ParsedActivity` so a new backend field fails `tsc` here.
 * `load_kg` is the weight the athlete lifted, never "load" (AC1.11).
 */
export const ACTIVITY_FIELD_LABELS: Record<keyof ParsedActivity, string> = {
  name_raw: "Activity name",
  canonical_id: "Matched activity",
  kind: "Type",
  duration_min: "Duration (min)",
  sets: "Sets",
  reps: "Reps",
  load_kg: "Weight lifted (kg)",
  count: "Count",
  count_unit: "Count unit",
  intensity: "Intensity",
  rpe: "RPE",
  side: "Side",
  confidence: "Confidence",
  source: "Source",
  assumptions: "Assumptions",
};

/** Label for a correction's `field` (a plain string in the API); unknown names are humanized. */
export function activityFieldLabel(field: string): string {
  return (ACTIVITY_FIELD_LABELS as Record<string, string | undefined>)[field] ?? humanize(field);
}

/**
 * Human names for the session-level fields `PATCH /sessions/{id}` can change, keyed by the API
 * field name. Exhaustive over `SessionPatch` so a new patchable field fails `tsc` here.
 * `duration_min` exists at both levels; the session one is the total.
 */
export const SESSION_FIELD_LABELS: Record<keyof SessionPatch, string> = {
  session_rpe: "Session RPE",
  duration_min: "Total duration (min)",
  surface: "Surface",
  notes: "Notes",
};

/** Label for a session-level correction's `field`; unknown names are humanized. */
export function sessionFieldLabel(field: string): string {
  return (SESSION_FIELD_LABELS as Record<string, string | undefined>)[field] ?? humanize(field);
}

export function optionsFrom<Value extends string>(
  labels: Record<Value, string>,
): ReadonlyArray<Option<Value>> {
  return (Object.keys(labels) as Value[]).map((value) => ({ value, label: labels[value] }));
}

export const SPORT_OPTIONS = optionsFrom(SPORT_LABELS);
export const UNITS_OPTIONS = optionsFrom(UNITS_LABELS);
export const ACTIVITY_KIND_OPTIONS = optionsFrom(ACTIVITY_KIND_LABELS);
export const INTENSITY_OPTIONS = optionsFrom(INTENSITY_LABELS);
export const SURFACE_OPTIONS = optionsFrom(SURFACE_LABELS);
export const SIDE_OPTIONS = optionsFrom(SIDE_LABELS);

/** Lookup with a readable fallback for values the client does not know yet. */
export function labelFor<Value extends string>(
  labels: Record<Value, string>,
  value: Value | null | undefined,
): string {
  if (value === null || value === undefined) return "Not set";
  return labels[value] ?? humanize(value);
}

/** `tennis_side_to_side_drill` -> `Tennis side to side drill`. */
export function humanize(id: string): string {
  const words = id.replace(/[_-]+/g, " ").trim();
  if (words.length === 0) return id;
  return words.charAt(0).toUpperCase() + words.slice(1);
}
