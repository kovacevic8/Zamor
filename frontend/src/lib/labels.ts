/**
 * Human labels for the backend enums. The value sets come from the generated schema
 * (`Record<Enum, string>` fails to compile when the backend adds or removes a member), only the
 * wording is local. Copy follows docs/SAFETY_AND_LANGUAGE.md: no medical, risk or load wording.
 */
import type {
  ActivityKind,
  DataCategory,
  GrantRole,
  GuardianLinkStatus,
  PlanStatus,
  MembershipStatus,
  PrimaryUse,
  RecordStatus,
  RecordType,
  TeamRole,
  EquipmentEventKind,
  EquipmentKind,
  Handedness,
  HumidityBand,
  Backhand,
  MatchFormat,
  MatchResult,
  RetiredBy,
  TemperatureBand,
  TensionUnit,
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

/**
 * Order matters: tennis first (the first supported sport, docs/ROADMAP.md Phase 7), then the
 * other sports roughly by expected use, "Other" last. Phase 7 added softball, volleyball,
 * track & field and cycling.
 */
export const SPORT_LABELS: Record<Sport, string> = {
  tennis: "Tennis",
  running: "Running",
  strength: "Strength",
  soccer: "Soccer",
  basketball: "Basketball",
  swimming: "Swimming",
  baseball: "Baseball",
  softball: "Softball",
  golf: "Golf",
  volleyball: "Volleyball",
  track_field: "Track & field",
  cycling: "Cycling",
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
  ai_estimated: "Filled in by AI",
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
  // The one patchable activity field that is not a `ParsedActivity` field (entered by hand).
  if (field === "reported_distance_m") return "Distance";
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
  temperature_band: "Temperature",
  humidity_band: "Humidity",
  indoor: "Indoor or outdoor",
  start_time: "Start time",
  effort_legs: "Legs (your own rating)",
  effort_upper_body: "Upper body (your own rating)",
  effort_breathing: "Breathing (your own rating)",
};

/** Label for a session-level correction's `field`; unknown names are humanized. */
export function sessionFieldLabel(field: string): string {
  return (SESSION_FIELD_LABELS as Record<string, string | undefined>)[field] ?? humanize(field);
}

// --- Tennis depth (Phase 4) ------------------------------------------------------------------

/** A match result as the athlete reports it. */
export const MATCH_RESULT_LABELS: Record<MatchResult, string> = {
  won: "Won",
  lost: "Lost",
  retired: "Retired",
  walkover: "Walkover",
  unfinished: "Unfinished",
};

/** How a match was played (migration 0030), as the athlete entered it. */
export const MATCH_FORMAT_LABELS: Record<MatchFormat, string> = {
  best_of_3: "Best of 3",
  best_of_5: "Best of 5",
  pro_set: "Pro set",
  tiebreak_sets: "Tiebreak sets",
  other: "Other",
};

/** The backhand on the profile (migration 0030). */
export const BACKHAND_LABELS: Record<Backhand, string> = {
  one_handed: "One-handed",
  two_handed: "Two-handed",
};

/** Who retired (Phase 5 T0): chips on the match form, shown only for a retirement. */
export const RETIRED_BY_LABELS: Record<RetiredBy, string> = {
  self: "I retired",
  opponent: "Opponent retired",
};

/** The same, inside the one-line match summary ("Retired · 6-4 2-1 ret · opponent retired"). */
export const RETIRED_BY_SUMMARY_LABELS: Record<RetiredBy, string> = {
  self: "you retired",
  opponent: "opponent retired",
};

/** The athlete's own weather words; context only, never a load modifier (Phase 4 decision 3). */
export const TEMPERATURE_BAND_LABELS: Record<TemperatureBand, string> = {
  cool: "Cool",
  mild: "Mild",
  warm: "Warm",
  hot: "Hot",
};

export const HUMIDITY_BAND_LABELS: Record<HumidityBand, string> = {
  low: "Low humidity",
  moderate: "Moderate humidity",
  high: "High humidity",
};

export const EQUIPMENT_KIND_LABELS: Record<EquipmentKind, string> = {
  racket: "Racket",
  strings: "Strings",
  shoes: "Shoes",
};

/** Plural headings for the equipment list on /you. */
export const EQUIPMENT_KIND_HEADINGS: Record<EquipmentKind, string> = {
  racket: "Rackets",
  strings: "Strings",
  shoes: "Shoes",
};

export const EQUIPMENT_EVENT_KIND_LABELS: Record<EquipmentEventKind, string> = {
  restrung: "Restrung",
  replaced: "Replaced",
  started_using: "Started using",
  retired: "Retired",
};

export const TENSION_UNIT_LABELS: Record<TensionUnit, string> = {
  kg: "kg",
  lb: "lb",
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

export const MATCH_RESULT_OPTIONS = optionsFrom(MATCH_RESULT_LABELS);
export const RETIRED_BY_OPTIONS = optionsFrom(RETIRED_BY_LABELS);
export const TEMPERATURE_BAND_OPTIONS = optionsFrom(TEMPERATURE_BAND_LABELS);
export const HUMIDITY_BAND_OPTIONS = optionsFrom(HUMIDITY_BAND_LABELS);
export const EQUIPMENT_KIND_OPTIONS = optionsFrom(EQUIPMENT_KIND_LABELS);
export const EQUIPMENT_EVENT_KIND_OPTIONS = optionsFrom(EQUIPMENT_EVENT_KIND_LABELS);
export const TENSION_UNIT_OPTIONS = optionsFrom(TENSION_UNIT_LABELS);
export const HANDEDNESS_OPTIONS = optionsFrom(HANDEDNESS_LABELS);
export const MATCH_FORMAT_OPTIONS = optionsFrom(MATCH_FORMAT_LABELS);
export const BACKHAND_OPTIONS = optionsFrom(BACKHAND_LABELS);

// --- Sharing (Phase 5) -----------------------------------------------------------------------

/** Who a grant is for. Roles are distinct: a physio grant gives a coach nothing. */
export const GRANT_ROLE_LABELS: Record<GrantRole, string> = {
  coach: "Coach",
  s_and_c: "S&C coach",
  physio: "Physio",
  guardian: "Guardian",
  family: "Family member",
  clinician: "Clinician",
  nutritionist: "Nutritionist",
  sport_psychologist: "Sport psychologist",
  athletic_trainer: "Athletic trainer",
};

/**
 * Data categories, named one by one. `journal` and `cycle` are not shareable in Phase 5 (the
 * API answers 422); they have labels only so an access-log row or a newer backend never shows a
 * raw id.
 */
export const DATA_CATEGORY_LABELS: Record<DataCategory, string> = {
  training: "Training",
  load: "Load",
  wellness: "Wellness",
  soreness: "Soreness and pain",
  journal: "Journal",
  matches: "Matches",
  cycle: "Cycle",
  clinical: "Clinical notes",
  restriction_summary: "Restriction summaries",
  nutrition: "Nutrition notes",
  mental_health: "Sport psychology notes",
};

export const GUARDIAN_LINK_STATUS_LABELS: Record<GuardianLinkStatus, string> = {
  pending_acceptance: "Waiting for acceptance",
  cooling_off: "Waiting period",
  active: "Linked",
  cancelled: "Cancelled",
  ended: "Ended",
};

// --- Planning (Phase 5) ----------------------------------------------------------------------

/** A planned session's status in words (`PlanStatus`); the screens add a shape so colour is never the only signal. */
export const PLAN_STATUS_LABELS: Record<PlanStatus, string> = {
  proposed: "Open",
  accepted: "Accepted",
  declined: "Declined",
  withdrawn: "Withdrawn",
};

// --- Teams and records (Phase 7b) ------------------------------------------------------------

/** Roles in a team (`TeamRole`). Membership alone never shows anyone's data. */
export const TEAM_ROLE_LABELS: Record<TeamRole, string> = {
  org_admin: "Organization admin",
  team_manager: "Team manager",
  coach: "Coach",
  s_and_c: "S&C coach",
  physio: "Physio",
  clinician: "Clinician",
  nutritionist: "Nutritionist",
  sport_psychologist: "Sport psychologist",
  athletic_trainer: "Athletic trainer",
  athlete: "Athlete",
};

export const MEMBERSHIP_STATUS_LABELS: Record<MembershipStatus, string> = {
  invited: "Invited",
  active: "Active",
  suspended: "Paused",
  ended: "Ended",
};

/** Record types in plain words (`RecordType`). */
export const RECORD_TYPE_LABELS: Record<RecordType, string> = {
  practice_note: "Practice note",
  clinical_note: "Clinical note",
  restriction_summary: "Restriction summary",
  nutrition_note: "Nutrition note",
  psych_note: "Sport psychology note",
};

/** Record statuses (`RecordStatus`); the screens add a word, never colour alone. */
export const RECORD_STATUS_LABELS: Record<RecordStatus, string> = {
  draft: "Draft",
  approved: "Approved",
  superseded: "Replaced by a newer version",
  archived: "Archived",
};

/** "How will you use Zamor?" (`UserOut.primary_use`, Phase 7b). */
export const PRIMARY_USE_LABELS: Record<PrimaryUse, string> = {
  athlete: "As an athlete",
  staff: "As a coach or staff member",
  guardian: "As a parent or guardian",
};
