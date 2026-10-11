/**
 * Equipment descriptors (docs/API.md "Equipment"; Phase 4 decision 5: display only). The text is
 * the frontend's: "Restrung 12 hours of tennis ago" from `usage_minutes_since_last_event`, in
 * whole hours. Never wear, condition or body wording: hours of logged tennis are all it knows.
 */
import type { EquipmentDetails, EquipmentEventKind, EquipmentOut } from "@/lib/api/types";
import { dayShort } from "@/lib/load/week";
import { NOT_IN_USE_LABEL, NO_START_DATE_MESSAGE } from "./copy";

/** Events after which the hours count again from zero (`USAGE_RESET_EVENTS` in the backend). */
export const USAGE_RESET_EVENTS: ReadonlySet<EquipmentEventKind> = new Set(["restrung", "replaced", "started_using"]);

const EVENT_VERB: Record<"restrung" | "replaced" | "started_using", string> = {
  restrung: "Restrung",
  replaced: "Replaced",
  started_using: "Started using it",
};

/** `750` minutes -> `"12 hours of tennis"`; under half an hour -> `"less than an hour of tennis"`. */
export function hoursOfTennis(minutes: number): string {
  const hours = Math.round(minutes / 60);
  if (hours === 0) return "less than an hour of tennis";
  return hours === 1 ? "1 hour of tennis" : `${String(hours)} hours of tennis`;
}

/**
 * The usage line of one item:
 * - retired (inactive): "Not in use";
 * - no restrung/replaced/started-using date yet: a prompt to add one;
 * - no tennis since: "Restrung on Mon 5 Oct, no tennis logged since";
 * - else "Restrung 12 hours of tennis ago" (the verb of the latest event when it is a reset
 *   event; when the latest event is "retired", the neutral "12 hours of tennis since the last
 *   restring, replacement or start date").
 */
export function describeUsage(item: Pick<EquipmentOut, "active" | "last_event" | "usage_minutes_since_last_event">): string {
  if (!item.active) return NOT_IN_USE_LABEL;
  const minutes = item.usage_minutes_since_last_event;
  if (minutes === null) return NO_START_DATE_MESSAGE;
  const last = item.last_event;
  if (last && last.kind !== "retired") {
    const verb = EVENT_VERB[last.kind];
    if (minutes <= 0) return `${verb} on ${dayShort(last.date)}, no tennis logged since`;
    return `${verb} ${hoursOfTennis(minutes)} ago`;
  }
  if (minutes <= 0) return "No tennis logged since the last restring, replacement or start date";
  const hours = hoursOfTennis(minutes);
  return `${hours.charAt(0).toUpperCase()}${hours.slice(1)} since the last restring, replacement or start date`;
}

/** "Pro Staff 97 · 16x19" style details line for a list row; empty string when there are none. */
export function describeDetails(details: EquipmentDetails | null): string {
  if (!details) return "";
  const parts: string[] = [];
  if (details.model) parts.push(details.model);
  if (details.string_type) parts.push(details.string_type);
  if (details.tension !== null && details.tension !== undefined && details.tension_unit) {
    parts.push(`${String(details.tension)} ${details.tension_unit}`);
  }
  if (details.size) parts.push(`Size ${details.size}`);
  return parts.join(" · ");
}
