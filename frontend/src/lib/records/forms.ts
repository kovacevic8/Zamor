/**
 * Phase 7b record editor: which record types a person may start (a hint mirroring
 * `WRITER_ROLES_FOR_RECORD_TYPE`; the API decides and answers `404` otherwise), the editor's
 * state, validation and the `RecordCreate` / `RecordRevision` bodies. Pure, so the rules are
 * unit-tested without rendering. Clinical and sport-psychology notes are offered only while
 * `GET /records/capabilities` says `clinical_notes_enabled` (AC7b.8).
 */
import type { DataCategory, GrantRole, RecordCreate, RecordOut, RecordRevision, RecordType } from "@/lib/api/types";
import { addDays, isIsoDate } from "@/lib/load/week";
import { LINES_REQUIRED, PERIOD_ERROR, RECIPIENTS_REQUIRED, TEXT_REQUIRED } from "./copy";

export const MAX_LINES = 5;
export const MAX_LINE_CHARS = 120;
export const MAX_SUMMARY_DAYS = 90;
export const TEXT_MAX: Record<Exclude<RecordType, "restriction_summary">, number> = {
  practice_note: 4000,
  clinical_note: 8000,
  nutrition_note: 8000,
  psych_note: 8000,
};

/** Behind `CLINICAL_NOTES_ENABLED` (`RECORD_TYPES_BEHIND_CLINICAL_NOTES_SETTING`). */
export const GATED_TYPES: ReadonlySet<RecordType> = new Set<RecordType>(["clinical_note", "psych_note"]);

const HEALTH_STAFF: readonly GrantRole[] = ["physio", "athletic_trainer", "clinician"];

/** Grant role + the category its grant must name, per record type (P7-D6, P7-D28). */
const WRITERS: Record<RecordType, { roles: readonly GrantRole[]; category: DataCategory }> = {
  practice_note: { roles: ["coach", "s_and_c"], category: "training" },
  clinical_note: { roles: HEALTH_STAFF, category: "clinical" },
  restriction_summary: { roles: HEALTH_STAFF, category: "clinical" },
  nutrition_note: { roles: ["nutritionist"], category: "nutrition" },
  psych_note: { roles: ["sport_psychologist"], category: "wellness" },
};

const TYPE_ORDER: readonly RecordType[] = ["practice_note", "restriction_summary", "clinical_note", "nutrition_note", "psych_note"];

/** Types a grantee in `role` holding `categories` may start, gated ones only when enabled. */
export function writableTypes(role: GrantRole | null, categories: readonly DataCategory[], clinicalEnabled: boolean): RecordType[] {
  if (role === null) return [];
  return TYPE_ORDER.filter((type) => {
    if (GATED_TYPES.has(type) && !clinicalEnabled) return false;
    const writer = WRITERS[type];
    return writer.roles.includes(role) && categories.includes(writer.category);
  });
}

/** The athlete writes practice notes about themselves only (never clinical notes, P7-D6). */
export const OWN_WRITABLE_TYPES: readonly RecordType[] = ["practice_note"];

export type RecordForm = {
  recordType: RecordType;
  teamId: string | null;
  eventDate: string;
  text: string;
  lines: string[];
  effectiveFrom: string;
  endsAt: string;
  recipients: string[];
};

export type RecordFormErrors = Partial<Record<"text" | "lines" | "period" | "recipients", string>>;

export function emptyRecordForm(recordType: RecordType, today: string, teamId: string | null = null): RecordForm {
  return {
    recordType,
    teamId,
    eventDate: today,
    text: "",
    lines: [""],
    effectiveFrom: today,
    endsAt: addDays(today, 14),
    recipients: [],
  };
}

/** The form for a new version of `record` (text or lines, dates and recipients as they are). */
export function formFromRecord(record: RecordOut, eventDate: string): RecordForm {
  const base = emptyRecordForm(record.record_type, eventDate, record.team_id);
  if (record.record_type === "restriction_summary") {
    const payload = record.payload;
    return {
      ...base,
      lines: payload.lines.length > 0 ? [...payload.lines] : [""],
      effectiveFrom: payload.effective_from,
      endsAt: payload.ends_at,
      recipients: (payload.recipients ?? []).map((recipient) => recipient.user_id),
    };
  }
  return { ...base, text: record.payload.text };
}

function filledLines(lines: readonly string[]): string[] {
  return lines.map((line) => line.trim()).filter((line) => line.length > 0);
}

export function validateRecordForm(form: RecordForm): RecordFormErrors {
  const errors: RecordFormErrors = {};
  if (form.recordType === "restriction_summary") {
    const lines = filledLines(form.lines);
    if (lines.length === 0 || lines.length > MAX_LINES || lines.some((line) => line.length > MAX_LINE_CHARS)) errors.lines = LINES_REQUIRED;
    if (
      !isIsoDate(form.effectiveFrom) ||
      !isIsoDate(form.endsAt) ||
      form.endsAt < form.effectiveFrom ||
      form.endsAt > addDays(form.effectiveFrom, MAX_SUMMARY_DAYS)
    ) {
      errors.period = PERIOD_ERROR;
    }
    if (form.recipients.length === 0) errors.recipients = RECIPIENTS_REQUIRED;
    return errors;
  }
  const text = form.text.trim();
  if (text.length === 0 || text.length > TEXT_MAX[form.recordType]) errors.text = TEXT_REQUIRED;
  return errors;
}

/** Noon of the chosen local day, as a timezone-aware instant (the API needs one). */
export function eventAtFor(date: string): string {
  const [y, m, d] = date.split("-").map(Number);
  return new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1, 12, 0, 0).toISOString();
}

/** `athleteId` null: the caller's own practice note. */
export function toRecordCreate(form: RecordForm, athleteId: string | null): RecordCreate {
  const common = { team_id: form.teamId, event_at: eventAtFor(form.eventDate) };
  switch (form.recordType) {
    case "practice_note":
      return { ...common, record_type: "practice_note", athlete_id: athleteId, payload: { text: form.text.trim() } };
    case "restriction_summary":
      return {
        ...common,
        record_type: "restriction_summary",
        athlete_id: athleteId ?? "",
        payload: {
          lines: filledLines(form.lines),
          effective_from: form.effectiveFrom,
          ends_at: form.endsAt,
          recipient_user_ids: [...form.recipients],
        },
      };
    default:
      return { ...common, record_type: form.recordType, athlete_id: athleteId ?? "", payload: { text: form.text.trim() } };
  }
}

export function toRecordRevision(form: RecordForm, baseVersion: number): RecordRevision {
  const common = { base_version: baseVersion, event_at: eventAtFor(form.eventDate) };
  if (form.recordType === "restriction_summary") {
    return {
      ...common,
      record_type: "restriction_summary",
      payload: {
        lines: filledLines(form.lines),
        effective_from: form.effectiveFrom,
        ends_at: form.endsAt,
        recipient_user_ids: [...form.recipients],
      },
    };
  }
  return { ...common, record_type: form.recordType, payload: { text: form.text.trim() } };
}

/** One readable line for a list row: the note's first line, or the summary's lines joined. */
export function recordPreview(record: RecordOut): string {
  if (record.record_type === "restriction_summary") return record.payload.lines.join(" · ");
  const first = record.payload.text.split("\n")[0] ?? "";
  return first.length > 140 ? `${first.slice(0, 139)}…` : first;
}
