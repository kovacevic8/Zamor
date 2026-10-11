/** Equipment and equipment-date forms (docs/API.md "Equipment": `EquipmentIn`, `EquipmentEventIn`). */
import type { EquipmentDetails, EquipmentEventIn, EquipmentEventKind, EquipmentIn, EquipmentKind, TensionUnit } from "@/lib/api/types";
import { parseIsoDate } from "@/lib/format";
import {
  EQUIPMENT_NAME_ERROR,
  EQUIPMENT_SIZE_ERROR,
  EQUIPMENT_TENSION_ERROR,
  EQUIPMENT_TEXT_ERROR,
  EVENT_DATE_ERROR,
  EVENT_NOTE_ERROR,
} from "./copy";

export const EQUIPMENT_TEXT_MAX = 80;
export const EQUIPMENT_SIZE_MAX = 20;
export const TENSION_MAX = 90;
export const EVENT_NOTE_MAX = 300;

export type EquipmentForm = {
  kind: EquipmentKind;
  name: string;
  model: string;
  string_type: string;
  tension: string;
  tension_unit: TensionUnit;
  size: string;
  /** Optional: recorded as a "started using" date right after the item is created. */
  started_on: string;
};

export type EquipmentFormErrors = Partial<Record<"name" | "model" | "string_type" | "tension" | "size" | "started_on", string>>;

export function emptyEquipmentForm(kind: EquipmentKind = "racket"): EquipmentForm {
  return { kind, name: "", model: "", string_type: "", tension: "", tension_unit: "kg", size: "", started_on: "" };
}

/** Which detail fields each kind shows (the API accepts any of them on any kind). */
export const DETAIL_FIELDS: Record<EquipmentKind, ReadonlyArray<"model" | "string_type" | "tension" | "size">> = {
  racket: ["model", "string_type", "tension"],
  strings: ["string_type", "tension"],
  shoes: ["model", "size"],
};

function tooLong(value: string, max: number): boolean {
  return value.trim().length > max;
}

export function validateEquipmentForm(form: EquipmentForm, today: string): EquipmentFormErrors {
  const errors: EquipmentFormErrors = {};
  const name = form.name.trim();
  if (name.length === 0 || name.length > EQUIPMENT_TEXT_MAX) errors.name = EQUIPMENT_NAME_ERROR;
  const fields = DETAIL_FIELDS[form.kind];
  if (fields.includes("model") && tooLong(form.model, EQUIPMENT_TEXT_MAX)) errors.model = EQUIPMENT_TEXT_ERROR;
  if (fields.includes("string_type") && tooLong(form.string_type, EQUIPMENT_TEXT_MAX)) errors.string_type = EQUIPMENT_TEXT_ERROR;
  if (fields.includes("size") && tooLong(form.size, EQUIPMENT_SIZE_MAX)) errors.size = EQUIPMENT_SIZE_ERROR;
  if (fields.includes("tension") && form.tension.trim() !== "") {
    const tension = Number(form.tension);
    if (!Number.isFinite(tension) || tension <= 0 || tension > TENSION_MAX) errors.tension = EQUIPMENT_TENSION_ERROR;
  }
  if (form.started_on !== "" && (!parseIsoDate(form.started_on) || form.started_on > today)) errors.started_on = EVENT_DATE_ERROR;
  return errors;
}

function text(value: string): string | null {
  const trimmed = value.trim();
  return trimmed.length > 0 ? trimmed : null;
}

export function formToEquipmentIn(form: EquipmentForm): EquipmentIn {
  const fields = DETAIL_FIELDS[form.kind];
  const details: EquipmentDetails = {};
  if (fields.includes("model") && text(form.model)) details.model = text(form.model);
  if (fields.includes("string_type") && text(form.string_type)) details.string_type = text(form.string_type);
  if (fields.includes("tension") && form.tension.trim() !== "") {
    details.tension = Number(form.tension);
    details.tension_unit = form.tension_unit;
  }
  if (fields.includes("size") && text(form.size)) details.size = text(form.size);
  return {
    kind: form.kind,
    name: form.name.trim(),
    details: Object.keys(details).length > 0 ? details : null,
    active: true,
  };
}

export type EventForm = { kind: EquipmentEventKind; date: string; note: string };
export type EventFormErrors = Partial<Record<"date" | "note", string>>;

export function emptyEventForm(today: string, kind: EquipmentEventKind = "restrung"): EventForm {
  return { kind, date: today, note: "" };
}

export function validateEventForm(form: EventForm, today: string): EventFormErrors {
  const errors: EventFormErrors = {};
  if (!parseIsoDate(form.date) || form.date > today) errors.date = EVENT_DATE_ERROR;
  if (form.note.trim().length > EVENT_NOTE_MAX) errors.note = EVENT_NOTE_ERROR;
  return errors;
}

export function formToEventIn(form: EventForm): EquipmentEventIn {
  return { kind: form.kind, date: form.date, note: text(form.note) };
}
