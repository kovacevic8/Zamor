/**
 * Stateful stand-ins for the illness note endpoints, re-exported by `fixtureEndpoints.ts` and
 * reset by its `resetFixtureState()`. Behaviour follows docs/API.md "Illness notes": the list is
 * filtered by the range, oldest first, with the distinct `dates`; a date after `ILLNESS_TODAY` is
 * a 422 `date_in_future`; no symptom is a 422; an unknown id is a 404; `guidance` is computed
 * from the note's own ticks like the server does. Starts empty: seed with
 * `setFixtureIllnessNotes(seededIllnessNotes())`.
 */
import { vi } from "vitest";
import { ApiError } from "@/lib/api/client";
import type { IllnessNoteIn, IllnessNoteListResponse, IllnessNoteOut, IllnessOptionsResponse } from "@/lib/api/types";
import { ILLNESS_OPTIONS_FIXTURE, ILLNESS_SYMPTOM_ORDER, ILLNESS_TODAY, illnessGuidance } from "./illnessFixtures";
import { validationFailure } from "./validationFixtures";

let notes: IllnessNoteOut[] = [];
let seq = 0;

function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => {
    setTimeout(() => resolve(value), 0);
  });
}

function fail(status: number, code: string, message: string): Promise<never> {
  return Promise.reject(new ApiError({ status, code, message }));
}

function invalid(body: IllnessNoteIn): Promise<never> | null {
  if (body.date > ILLNESS_TODAY) return fail(422, "date_in_future", "That date hasn't happened yet.");
  if (body.symptoms.length === 0) return Promise.reject(validationFailure("symptoms", "too_short", "List should have at least 1 item after validation, not 0"));
  if ((body.note ?? "").length > 500) return Promise.reject(validationFailure("note", "string_too_long", "String should have at most 500 characters"));
  return null;
}

function stored(id: string, body: IllnessNoteIn): IllnessNoteOut {
  const symptoms = ILLNESS_SYMPTOM_ORDER.filter((symptom) => body.symptoms.includes(symptom));
  const note = (body.note ?? "").trim();
  return { id, date: body.date, symptoms, trained: body.trained, note: note.length > 0 ? note : null, guidance: illnessGuidance(symptoms) };
}

export const listIllnessNotes = vi.fn((start: string, end: string): Promise<IllnessNoteListResponse> => {
  const items = notes.filter((note) => note.date >= start && note.date <= end).sort((a, b) => a.date.localeCompare(b.date));
  return settle({ items, dates: [...new Set(items.map((note) => note.date))], start, end });
});

export const getIllnessOptions = vi.fn((): Promise<IllnessOptionsResponse> => settle(ILLNESS_OPTIONS_FIXTURE));

export const createIllnessNote = vi.fn((body: IllnessNoteIn): Promise<IllnessNoteOut> => {
  const problem = invalid(body);
  if (problem) return problem;
  seq += 1;
  const note = stored(`1b000000-0000-4000-8000-${String(seq).padStart(12, "0")}`, body);
  notes = [...notes, note];
  return settle(note);
});

export const updateIllnessNote = vi.fn((id: string, body: IllnessNoteIn): Promise<IllnessNoteOut> => {
  if (!notes.some((note) => note.id === id)) return fail(404, "not_found", "Not found.");
  const problem = invalid(body);
  if (problem) return problem;
  const next = stored(id, body);
  notes = notes.map((note) => (note.id === id ? next : note));
  return settle(next);
});

export const deleteIllnessNote = vi.fn((id: string): Promise<void> => {
  if (!notes.some((note) => note.id === id)) return fail(404, "not_found", "Not found.");
  notes = notes.filter((note) => note.id !== id);
  return settle(undefined);
});

/** Replaces the stored notes (e.g. with `seededIllnessNotes()`). */
export function setFixtureIllnessNotes(next: IllnessNoteOut[]): void {
  notes = next;
}

export const ILLNESS_FIXTURE_FNS = [listIllnessNotes, getIllnessOptions, createIllnessNote, updateIllnessNote, deleteIllnessNote] as const;

export function resetIllnessFixtureState(): void {
  notes = [];
  seq = 0;
  for (const fn of ILLNESS_FIXTURE_FNS) fn.mockClear();
}
