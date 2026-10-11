/** Tournament create/edit (docs/API.md "Tournaments and brief": `TournamentIn` / `TournamentPatch`). */
import type { Surface, TournamentIn, TournamentOut, TournamentPatch } from "@/lib/api/types";
import { parseIsoDate } from "@/lib/format";
import {
  TOURNAMENT_DATE_ERROR,
  TOURNAMENT_LENGTH_ERROR,
  TOURNAMENT_LOCATION_ERROR,
  TOURNAMENT_NAME_ERROR,
  TOURNAMENT_ORDER_ERROR,
} from "./copy";

export const TOURNAMENT_TEXT_MAX = 120;
export const TOURNAMENT_MAX_DAYS_AFTER_START = 31;

export type TournamentForm = {
  name: string;
  start_date: string;
  end_date: string;
  surface: Surface | "";
  location: string;
};

export type TournamentFormErrors = Partial<Record<keyof TournamentForm, string>>;

export function emptyTournamentForm(today: string = ""): TournamentForm {
  return { name: "", start_date: today, end_date: today, surface: "", location: "" };
}

export function tournamentToForm(tournament: TournamentOut): TournamentForm {
  return {
    name: tournament.name,
    start_date: tournament.start_date,
    end_date: tournament.end_date,
    surface: tournament.surface ?? "",
    location: tournament.location ?? "",
  };
}

function daysBetween(start: string, end: string): number | null {
  const a = parseIsoDate(start);
  const b = parseIsoDate(end);
  if (!a || !b) return null;
  return Math.round((Date.UTC(b.getFullYear(), b.getMonth(), b.getDate()) - Date.UTC(a.getFullYear(), a.getMonth(), a.getDate())) / 86_400_000);
}

export function validateTournamentForm(form: TournamentForm): TournamentFormErrors {
  const errors: TournamentFormErrors = {};
  const name = form.name.trim();
  if (name.length === 0 || name.length > TOURNAMENT_TEXT_MAX) errors.name = TOURNAMENT_NAME_ERROR;
  if (!parseIsoDate(form.start_date)) errors.start_date = TOURNAMENT_DATE_ERROR;
  if (!parseIsoDate(form.end_date)) errors.end_date = TOURNAMENT_DATE_ERROR;
  if (!errors.start_date && !errors.end_date) {
    const days = daysBetween(form.start_date, form.end_date) ?? 0;
    if (days < 0) errors.end_date = TOURNAMENT_ORDER_ERROR;
    else if (days > TOURNAMENT_MAX_DAYS_AFTER_START) errors.end_date = TOURNAMENT_LENGTH_ERROR;
  }
  if (form.location.trim().length > TOURNAMENT_TEXT_MAX) errors.location = TOURNAMENT_LOCATION_ERROR;
  return errors;
}

export function formToTournamentIn(form: TournamentForm): TournamentIn {
  const location = form.location.trim();
  return {
    name: form.name.trim(),
    start_date: form.start_date,
    end_date: form.end_date,
    surface: form.surface === "" ? null : form.surface,
    location: location.length > 0 ? location : null,
  };
}

/** The `TournamentPatch` for the fields that changed; empty when nothing did. */
export function tournamentDiff(before: TournamentOut, form: TournamentForm): TournamentPatch {
  const after = formToTournamentIn(form);
  const patch: TournamentPatch = {};
  if (after.name !== before.name) patch.name = after.name;
  if (after.start_date !== before.start_date) patch.start_date = after.start_date;
  if (after.end_date !== before.end_date) patch.end_date = after.end_date;
  if ((after.surface ?? null) !== before.surface) patch.surface = after.surface ?? null;
  if ((after.location ?? null) !== before.location) patch.location = after.location ?? null;
  return patch;
}
