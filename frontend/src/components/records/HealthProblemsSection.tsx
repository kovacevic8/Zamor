"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button, ChoiceGroup, ErrorMessage, Input, Select, Spinner, TextArea } from "@/components/ui";
import { createHealthProblem, deleteHealthProblem, updateHealthProblem } from "@/lib/api/endpoints";
import type { HealthProblemOut, HealthProblemSide } from "@/lib/api/types";
import { useMutation } from "@/lib/phase3/hooks";
import type { BodyAreasResponse } from "@/lib/phase3/types";
import {
  ADD_PROBLEM_LABEL,
  AREA_LABEL,
  AREA_PLACEHOLDER,
  CANCEL_LABEL,
  DAYS_MISSED_LABEL,
  DELETED_MESSAGE,
  DELETE_ERROR,
  DELETE_LABEL,
  DELETE_PROBLEM_QUESTION,
  EDIT_LABEL,
  EDIT_PROBLEM_HEADING,
  END_DATE_HINT,
  END_DATE_LABEL,
  KEEP_LABEL,
  NEW_PROBLEM_HEADING,
  NOTE_LABEL,
  NOT_SAID,
  ONSET_LABEL,
  PROBLEMS_EMPTY,
  PROBLEMS_HEADING,
  PROBLEMS_PRIVATE_NOTE,
  SAVED_MESSAGE,
  SAVE_ERROR,
  SAVE_LABEL,
  SIDE_LABEL,
  SUDDEN_LABEL,
  SUDDEN_NO,
  SUDDEN_YES,
  deleteProblemName,
  editProblemName,
  problemLine,
} from "@/lib/records/healthCopy";
import {
  MAX_DAYS_MISSED,
  NOTE_MAX,
  PROBLEM_FIELD_ORDER,
  emptyProblemForm,
  problemFormFrom,
  toHealthProblemIn,
  validateProblemForm,
  type ProblemForm,
  type ProblemFormErrors,
  type SuddenChoice,
} from "@/lib/records/healthForms";
import { useHealthProblems, useRecordBodyAreas } from "@/lib/records/healthHooks";

const SUDDEN_OPTIONS: ReadonlyArray<{ value: SuddenChoice; label: string }> = [
  { value: "yes", label: SUDDEN_YES },
  { value: "no", label: SUDDEN_NO },
  { value: "unknown", label: NOT_SAID },
];

const FIELD_IDS: Record<(typeof PROBLEM_FIELD_ORDER)[number], string> = {
  onsetDate: "problem-onset",
  area: "problem-area",
  daysMissed: "problem-days-missed",
  endDate: "problem-end",
  note: "problem-note",
};

type ProblemFormProps = {
  today: string;
  lists: BodyAreasResponse;
  editing: HealthProblemOut | null;
  onSaved: () => void;
  onCancel: () => void;
};

/**
 * What the athlete noticed: when, where, which side, whether it began with a specific moment,
 * the days missed, an end date and a private note. There is no field for a cause or a name for
 * it, here or on the server.
 */
function HealthProblemForm({ today, lists, editing, onSaved, onCancel }: ProblemFormProps) {
  const [form, setForm] = useState<ProblemForm>(() => (editing ? problemFormFrom(editing) : emptyProblemForm(today)));
  const [errors, setErrors] = useState<ProblemFormErrors>({});
  const create = useMutation(createHealthProblem, SAVE_ERROR);
  const replace = useMutation(updateHealthProblem, SAVE_ERROR);
  const save = editing ? replace : create;
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  function update<K extends keyof ProblemForm>(key: K, value: ProblemForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    save.clearError();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateProblemForm(form, today);
    setErrors(found);
    const first = PROBLEM_FIELD_ORDER.find((key) => found[key]);
    if (first) {
      document.getElementById(FIELD_IDS[first])?.focus();
      return;
    }
    const body = toHealthProblemIn(form);
    const saved = editing ? await replace.run(editing.id, body) : await create.run(body);
    if (saved) onSaved();
  }

  // An area the list no longer names (an older record) stays selectable under its stored name.
  const areaOptions = [
    { value: "", label: AREA_PLACEHOLDER },
    ...lists.areas.map((area) => ({ value: area.id, label: area.name })),
    ...(editing && !lists.areas.some((area) => area.id === editing.area) ? [{ value: editing.area, label: editing.area_name }] : []),
  ];

  return (
    <form noValidate onSubmit={(event) => void handleSubmit(event)} aria-labelledby="problem-form-heading" className="flex flex-col gap-4" data-testid="problem-form">
      <h3 id="problem-form-heading" ref={headingRef} tabIndex={-1} className="text-base font-bold">
        {editing ? EDIT_PROBLEM_HEADING : NEW_PROBLEM_HEADING}
      </h3>
      <div className="flex flex-col gap-4 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-10">
        <Input
          id={FIELD_IDS.onsetDate}
          type="date"
          label={ONSET_LABEL}
          max={today || undefined}
          value={form.onsetDate}
          error={errors.onsetDate}
          onChange={(event) => update("onsetDate", event.target.value)}
        />
        <Select id={FIELD_IDS.area} label={AREA_LABEL} options={areaOptions} value={form.area} error={errors.area} onChange={(event) => update("area", event.target.value)} />
        <Select
          id="problem-side"
          label={SIDE_LABEL}
          options={[{ value: "", label: NOT_SAID }, ...lists.sides.map((side) => ({ value: side.id, label: side.label }))]}
          value={form.side}
          onChange={(event) => update("side", event.target.value as HealthProblemSide | "")}
        />
        <ChoiceGroup label={SUDDEN_LABEL} options={SUDDEN_OPTIONS} value={form.sudden} onChange={(value) => update("sudden", value)} idPrefix="problem-sudden" />
        <Input
          id={FIELD_IDS.daysMissed}
          type="number"
          inputMode="numeric"
          min={0}
          max={MAX_DAYS_MISSED}
          step={1}
          label={DAYS_MISSED_LABEL}
          value={form.daysMissed}
          error={errors.daysMissed}
          onChange={(event) => update("daysMissed", event.target.value)}
        />
        <Input
          id={FIELD_IDS.endDate}
          type="date"
          label={END_DATE_LABEL}
          hint={END_DATE_HINT}
          optional
          min={form.onsetDate || undefined}
          max={today || undefined}
          value={form.endDate}
          error={errors.endDate}
          onChange={(event) => update("endDate", event.target.value)}
        />
      </div>
      <TextArea id={FIELD_IDS.note} label={NOTE_LABEL} optional rows={3} maxLength={NOTE_MAX} value={form.note} error={errors.note} onChange={(event) => update("note", event.target.value)} />
      {save.error ? <ErrorMessage>{save.error}</ErrorMessage> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="submit" loading={save.busy}>
          {SAVE_LABEL}
        </Button>
        <Button variant="secondary" disabled={save.busy} onClick={onCancel}>
          {CANCEL_LABEL}
        </Button>
      </div>
    </form>
  );
}

/**
 * "Health problems" on `/records`: the athlete's own private list (newest first), with add,
 * edit and delete. For every athlete, minors included; nobody else can read these.
 */
export function HealthProblemsSection({ today }: { today: string }) {
  const problems = useHealthProblems();
  const lists = useRecordBodyAreas();
  const [open, setOpen] = useState<HealthProblemOut | "new" | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const remove = useMutation(deleteHealthProblem, DELETE_ERROR);
  const addRef = useRef<HTMLButtonElement>(null);
  const refocus = useRef(false);

  useEffect(() => {
    if (open === null && refocus.current) {
      refocus.current = false;
      addRef.current?.focus();
    }
  }, [open]);

  function close(saved: boolean) {
    refocus.current = true;
    setOpen(null);
    if (saved) {
      setMessage(SAVED_MESSAGE);
      problems.reload();
    }
  }

  async function handleDelete(id: string) {
    const done = await remove.run(id);
    if (done === null) return;
    setConfirming(null);
    setMessage(DELETED_MESSAGE);
    problems.reload();
    addRef.current?.focus();
  }

  const items = problems.data?.items ?? [];
  const sideLabel = (side: HealthProblemSide | null) => (side === null ? null : (lists.data?.sides.find((option) => option.id === side)?.label ?? side));

  return (
    <section aria-labelledby="health-problems-heading" className="flex flex-col gap-3 border-t border-border/70 pt-5" data-testid="health-problems">
      <h2 id="health-problems-heading" className="text-lg font-bold">
        {PROBLEMS_HEADING}
      </h2>
      <p className="text-sm text-muted" data-testid="health-problems-note">
        {PROBLEMS_PRIVATE_NOTE}
      </p>
      {open !== null && lists.data ? (
        <HealthProblemForm key={open === "new" ? "new" : open.id} today={today} lists={lists.data} editing={open === "new" ? null : open} onSaved={() => close(true)} onCancel={() => close(false)} />
      ) : (
        <div>
          <Button
            ref={addRef}
            disabled={!lists.data}
            onClick={() => {
              setMessage(null);
              setConfirming(null);
              setOpen("new");
            }}
          >
            {ADD_PROBLEM_LABEL}
          </Button>
        </div>
      )}
      <p role="status" className="text-sm text-muted">
        {message}
      </p>
      {problems.loading && !problems.data ? <Spinner label="Fetching your health problems" /> : null}
      {problems.error ? <ErrorMessage>{problems.error}</ErrorMessage> : null}
      {lists.error ? <ErrorMessage>{lists.error}</ErrorMessage> : null}
      {problems.data && items.length === 0 ? <p className="text-sm text-muted">{PROBLEMS_EMPTY}</p> : null}
      {items.length > 0 ? (
        <ul aria-label={PROBLEMS_HEADING} className="flex flex-col">
          {items.map((item) => (
            <li key={item.id} className="flex flex-col gap-1 border-b border-border/70 py-3" data-testid="health-problem-row">
              <p className="text-sm">{problemLine(item, sideLabel(item.side))}</p>
              {item.note ? <p className="text-sm text-muted">{item.note}</p> : null}
              {confirming === item.id ? (
                <div role="group" aria-label={DELETE_PROBLEM_QUESTION} className="flex flex-wrap items-center gap-2">
                  <span className="text-sm">{DELETE_PROBLEM_QUESTION}</span>
                  <Button variant="secondary" loading={remove.busy} onClick={() => void handleDelete(item.id)}>
                    {DELETE_LABEL}
                  </Button>
                  <Button variant="ghost" disabled={remove.busy} onClick={() => setConfirming(null)}>
                    {KEEP_LABEL}
                  </Button>
                  {remove.error ? <ErrorMessage>{remove.error}</ErrorMessage> : null}
                </div>
              ) : (
                <div className="flex flex-wrap gap-2">
                  <Button
                    variant="ghost"
                    aria-label={editProblemName(item.area_name, item.onset_date)}
                    disabled={!lists.data}
                    onClick={() => {
                      setMessage(null);
                      setConfirming(null);
                      setOpen(item);
                    }}
                  >
                    {EDIT_LABEL}
                  </Button>
                  <Button
                    variant="ghost"
                    aria-label={deleteProblemName(item.area_name, item.onset_date)}
                    onClick={() => {
                      setMessage(null);
                      remove.clearError();
                      setConfirming(item.id);
                    }}
                  >
                    {DELETE_LABEL}
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
