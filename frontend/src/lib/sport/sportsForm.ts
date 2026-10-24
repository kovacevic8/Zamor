/**
 * Client-side rules for the sport picker (signup and /you), mirroring docs/API.md "Signup" and
 * `PATCH /auth/profile`: a main sport is required; up to `MAX_SECONDARY_SPORTS` distinct other
 * sports, none of them the main sport (`422 sports_conflict` on the server). The server stays the
 * source of truth; these checks only give the athlete a message before a request.
 */
import type { Sport } from "@/lib/api/types";
import { SPORT_OPTIONS } from "@/lib/labels";
import {
  MAX_SECONDARY_SPORTS,
  PRIMARY_SPORT_INVALID,
  PRIMARY_SPORT_REQUIRED,
  SECONDARY_SPORTS_INVALID,
  SECONDARY_SPORTS_TOO_MANY,
  SPORTS_CONFLICT_MESSAGE,
} from "./copy";

const SPORTS = new Set<string>(SPORT_OPTIONS.map((option) => option.value));

export function isSport(value: string): value is Sport {
  return SPORTS.has(value);
}

export type SportsValues = { primary_sport: Sport; secondary_sports: Sport[] };

export type SportsErrors = { primary_sport?: string; secondary_sports?: string };

export type SportsValidation = { ok: true; values: SportsValues } | { ok: false; errors: SportsErrors };

/** Validates a main sport and a list of other sports (duplicates in the list are collapsed). */
export function validateSports(primary: string, secondary: readonly string[]): SportsValidation {
  const errors: SportsErrors = {};
  if (primary.length === 0) errors.primary_sport = PRIMARY_SPORT_REQUIRED;
  else if (!isSport(primary)) errors.primary_sport = PRIMARY_SPORT_INVALID;

  const distinct = [...new Set(secondary)];
  if (distinct.some((sport) => !isSport(sport))) errors.secondary_sports = SECONDARY_SPORTS_INVALID;
  else if (distinct.length > MAX_SECONDARY_SPORTS) errors.secondary_sports = SECONDARY_SPORTS_TOO_MANY;
  else if (primary.length > 0 && distinct.includes(primary)) errors.secondary_sports = SPORTS_CONFLICT_MESSAGE;

  if (errors.primary_sport || errors.secondary_sports) return { ok: false, errors };
  return { ok: true, values: { primary_sport: primary as Sport, secondary_sports: distinct as Sport[] } };
}

/** The next list after tapping `sport`: added when absent, removed when present; order kept. */
export function toggleSport(list: readonly Sport[], sport: Sport): Sport[] {
  return list.includes(sport) ? list.filter((item) => item !== sport) : [...list, sport];
}

/** True when both lists hold the same sports in the same order. */
export function sameSports(a: readonly Sport[], b: readonly Sport[]): boolean {
  return a.length === b.length && a.every((sport, index) => sport === b[index]);
}
