/**
 * Human labels for the backend enums. The value sets come from the generated schema
 * (`Record<Enum, string>` fails to compile when the backend adds or removes a member), only the
 * wording is local. Copy follows docs/SAFETY_AND_LANGUAGE.md: no medical, risk or load wording.
 */
import type {
  ActivityKind,
  Handedness,
  Intensity,
  Side,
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
