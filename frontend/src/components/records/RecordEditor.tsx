"use client";

import { useState, type FormEvent } from "react";
import { EMAIL_NOT_VERIFIED, EmailGateNotice } from "@/components/auth/EmailGateNotice";
import { Button, ErrorMessage, FieldError, Input, Select, TextArea } from "@/components/ui";
import { createRecord, reviseRecord } from "@/lib/api/endpoints";
import type { RecordOut, RecordType } from "@/lib/api/types";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ADD_LINE,
  CANCEL_LABEL,
  EDITOR_HEADING,
  EFFECTIVE_FROM_LABEL,
  ENDS_AT_LABEL,
  EVENT_DATE_LABEL,
  LINES_HINT,
  LINES_LEGEND,
  NOT_AVAILABLE_FOR_ATHLETE,
  RECIPIENTS_EMPTY,
  RECIPIENTS_HINT,
  RECIPIENTS_LEGEND,
  RECORD_SAVE_ERROR,
  REMOVE_LINE,
  REVISE_HEADING,
  SAVE_DRAFT_LABEL,
  SCOPE_HINT,
  SCOPE_LABEL,
  SUMMARY_PERIOD_PASSED,
  TEXT_HINT,
  TEXT_LABEL,
  TYPE_LABEL,
  VERSION_CONFLICT,
  lineLabel,
  recordTypeLabel,
} from "@/lib/records/copy";
import {
  MAX_LINES,
  MAX_LINE_CHARS,
  TEXT_MAX,
  emptyRecordForm,
  formFromRecord,
  toRecordCreate,
  toRecordRevision,
  validateRecordForm,
  type RecordForm,
  type RecordFormErrors,
} from "@/lib/records/forms";
import { useRecipientOptions } from "@/lib/records/hooks";
import { roleLabel } from "@/lib/sharing/copy";

export type RecordScope = { teamId: string | null; label: string };

type RecordEditorProps = {
  /** The subject athlete; null = the caller's own practice note. */
  athleteId: string | null;
  /** Needed for the restriction-summary recipient picker (the subject's athlete id). */
  subjectAthleteId: string;
  types: readonly RecordType[];
  /** The contexts offered, per kind of note (a grant allows some kinds in some scopes only). */
  scopes: readonly RecordScope[] | ((type: RecordType) => readonly RecordScope[]);
  today: string;
  /** A new version of this record instead of a new record. */
  revising?: RecordOut;
  onSaved: (record: RecordOut) => void;
  onCancel: () => void;
};

function describeSaveError(status: number, code: string): string | null {
  if (code === "record_version_conflict") return VERSION_CONFLICT;
  if (code === "invalid_summary_period") return SUMMARY_PERIOD_PASSED;
  if (status === 404) return NOT_AVAILABLE_FOR_ATHLETE;
  return null;
}

/**
 * The record editor (Phase 7b): pick the kind of note (only the kinds this person may write;
 * clinical and sport-psychology notes only while the server allows them, AC7b.8), the context
 * (personal or a team), the date and the text, or for a restriction summary up to five lines,
 * the period and the recipients (only people the athlete shares restriction summaries with in
 * that context, P7-D14). Saving makes a draft that only the author sees; approving is a
 * separate step on the record.
 */
export function RecordEditor({ athleteId, subjectAthleteId, types, scopes: scopesProp, today, revising, onSaved, onCancel }: RecordEditorProps) {
  const scopesOf = (type: RecordType): readonly RecordScope[] => (typeof scopesProp === "function" ? scopesProp(type) : scopesProp);
  const [form, setForm] = useState<RecordForm>(() => {
    const type = types[0] ?? "practice_note";
    return revising ? formFromRecord(revising, today) : emptyRecordForm(type, today, scopesOf(type)[0]?.teamId ?? null);
  });
  const scopes = scopesOf(form.recordType);
  const [errors, setErrors] = useState<RecordFormErrors>({});
  const create = useMutation(createRecord, RECORD_SAVE_ERROR, describeSaveError);
  const revise = useMutation(reviseRecord, RECORD_SAVE_ERROR, describeSaveError);
  const save = revising ? revise : create;
  const summary = form.recordType === "restriction_summary";
  const recipients = useRecipientOptions(summary ? subjectAthleteId : null, form.teamId);
  const options = recipients.data?.items ?? [];

  function update<K extends keyof RecordForm>(key: K, value: RecordForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    save.clearError();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateRecordForm(form);
    setErrors(found);
    if (Object.keys(found).length > 0) {
      const first = (["text", "lines", "period", "recipients"] as const).find((key) => found[key]);
      const target = first === "text" ? "record-text" : first === "lines" ? "record-line-0" : first === "period" ? "record-effective-from" : "record-recipients";
      document.getElementById(target)?.focus();
      return;
    }
    const saved = revising ? await revise.run(revising.id, toRecordRevision(form, revising.version)) : await create.run(toRecordCreate(form, athleteId));
    if (saved) onSaved(saved);
  }

  return (
    <form
      noValidate
      onSubmit={(event) => void handleSubmit(event)}
      aria-labelledby="record-editor-heading"
      className="flex flex-col gap-4 rounded-card bg-surface p-4 shadow-card"
      data-testid="record-editor"
    >
      <h2 id="record-editor-heading" className="text-lg font-bold">
        {revising ? REVISE_HEADING : EDITOR_HEADING}
      </h2>
      {!revising && types.length > 1 ? (
        <Select
          id="record-type"
          label={TYPE_LABEL}
          options={types.map((type) => ({ value: type, label: recordTypeLabel(type) }))}
          value={form.recordType}
          onChange={(event) => {
            const type = event.target.value as RecordType;
            const allowed = scopesOf(type);
            setForm((current) => ({
              ...current,
              recordType: type,
              teamId: allowed.some((scope) => scope.teamId === current.teamId) ? current.teamId : (allowed[0]?.teamId ?? null),
            }));
            save.clearError();
          }}
        />
      ) : (
        <p className="text-sm font-semibold" data-testid="record-type-fixed">
          {recordTypeLabel(form.recordType)}
        </p>
      )}
      {!revising && scopes.length > 1 ? (
        <Select
          id="record-scope"
          label={SCOPE_LABEL}
          hint={SCOPE_HINT}
          options={scopes.map((scope) => ({ value: scope.teamId ?? "", label: scope.label }))}
          value={form.teamId ?? ""}
          onChange={(event) => update("teamId", event.target.value === "" ? null : event.target.value)}
        />
      ) : null}
      <Input id="record-event-date" type="date" label={EVENT_DATE_LABEL} max={today} value={form.eventDate} onChange={(event) => update("eventDate", event.target.value)} />
      {summary ? (
        <>
          <fieldset className="flex flex-col gap-2">
            <legend className="text-sm font-medium">{LINES_LEGEND}</legend>
            <p className="text-sm text-muted">{LINES_HINT}</p>
            {form.lines.map((line, index) => (
              <div key={index} className="flex items-end gap-2">
                <div className="min-w-0 flex-1">
                  <Input
                    id={`record-line-${String(index)}`}
                    label={lineLabel(index)}
                    maxLength={MAX_LINE_CHARS}
                    value={line}
                    onChange={(event) => update("lines", form.lines.map((value, i) => (i === index ? event.target.value : value)))}
                  />
                </div>
                {form.lines.length > 1 ? (
                  <Button variant="ghost" aria-label={`${REMOVE_LINE} ${lineLabel(index).toLowerCase()}`} onClick={() => update("lines", form.lines.filter((_, i) => i !== index))}>
                    {REMOVE_LINE}
                  </Button>
                ) : null}
              </div>
            ))}
            <FieldError id="record-lines-error">{errors.lines}</FieldError>
            {form.lines.length < MAX_LINES ? (
              <div>
                <Button variant="secondary" onClick={() => update("lines", [...form.lines, ""])}>
                  {ADD_LINE}
                </Button>
              </div>
            ) : null}
          </fieldset>
          <Input id="record-effective-from" type="date" label={EFFECTIVE_FROM_LABEL} value={form.effectiveFrom} onChange={(event) => update("effectiveFrom", event.target.value)} />
          <Input id="record-ends-at" type="date" label={ENDS_AT_LABEL} value={form.endsAt} error={errors.period} onChange={(event) => update("endsAt", event.target.value)} />
          <fieldset className="flex flex-col gap-2" id="record-recipients" tabIndex={-1} aria-describedby="record-recipients-hint">
            <legend className="text-sm font-medium">{RECIPIENTS_LEGEND}</legend>
            <p id="record-recipients-hint" className="text-sm text-muted">
              {RECIPIENTS_HINT}
            </p>
            {recipients.data && options.length === 0 ? <p className="text-sm text-muted">{RECIPIENTS_EMPTY}</p> : null}
            {recipients.data === null && !recipients.loading && !recipients.error ? <p className="text-sm text-muted">{NOT_AVAILABLE_FOR_ATHLETE}</p> : null}
            {options.map((option) => (
              <label key={option.user_id} className="flex min-h-11 items-center gap-3 rounded-button border border-border px-3 text-sm has-checked:border-primary has-checked:bg-primary-soft">
                <input
                  type="checkbox"
                  className="h-5 w-5 accent-primary"
                  checked={form.recipients.includes(option.user_id)}
                  onChange={(event) =>
                    update(
                      "recipients",
                      event.target.checked ? [...form.recipients, option.user_id] : form.recipients.filter((id) => id !== option.user_id),
                    )
                  }
                />
                <span>
                  {option.display_name ?? "A deleted account"} · {roleLabel(option.role)}
                </span>
              </label>
            ))}
            <FieldError id="record-recipients-error">{errors.recipients}</FieldError>
          </fieldset>
        </>
      ) : (
        <TextArea
          id="record-text"
          label={TEXT_LABEL}
          hint={TEXT_HINT}
          rows={5}
          maxLength={TEXT_MAX[form.recordType === "restriction_summary" ? "practice_note" : form.recordType]}
          value={form.text}
          error={errors.text}
          onChange={(event) => update("text", event.target.value)}
        />
      )}
      {save.code === EMAIL_NOT_VERIFIED ? <EmailGateNotice /> : save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={save.busy}>
          {SAVE_DRAFT_LABEL}
        </Button>
        <Button variant="secondary" disabled={save.busy} onClick={onCancel}>
          {CANCEL_LABEL}
        </Button>
      </div>
    </form>
  );
}
