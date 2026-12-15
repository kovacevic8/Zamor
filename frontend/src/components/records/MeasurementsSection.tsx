"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button, ErrorMessage, Input, Select, Spinner, TextArea } from "@/components/ui";
import { createMeasurement, deleteMeasurement, updateMeasurement } from "@/lib/api/endpoints";
import type { MeasurementKind, MeasurementKindOut, MeasurementOut } from "@/lib/api/types";
import { useMutation } from "@/lib/phase3/hooks";
import {
  ADD_MEASUREMENT_LABEL,
  CANCEL_LABEL,
  DELETED_MESSAGE,
  DELETE_ERROR,
  DELETE_LABEL,
  DELETE_MEASUREMENT_QUESTION,
  EDIT_LABEL,
  EDIT_MEASUREMENT_HEADING,
  KEEP_LABEL,
  KIND_LABEL,
  LEFT_LABEL,
  MEASURED_BY_LABEL,
  MEASURED_ON_LABEL,
  MEASUREMENTS_EMPTY,
  MEASUREMENTS_HEADING,
  MEASUREMENTS_NOTE,
  NEW_MEASUREMENT_HEADING,
  NOTE_LABEL,
  RIGHT_LABEL,
  SAVED_MESSAGE,
  SAVE_ERROR,
  SAVE_LABEL,
  UNIT_LABEL,
  VALUES_HINT,
  VALUES_LEGEND,
  deleteMeasurementName,
  editMeasurementName,
  measuredLine,
  sidesLine,
} from "@/lib/records/healthCopy";
import {
  MEASURED_BY_MAX,
  MEASUREMENT_FIELD_ORDER,
  NOTE_MAX,
  UNIT_MAX,
  emptyMeasurementForm,
  groupMeasurements,
  measurementFormFrom,
  toMeasurementIn,
  validateMeasurementForm,
  withKind,
  type MeasurementForm,
  type MeasurementFormErrors,
} from "@/lib/records/healthForms";
import { useMeasurementKinds, useMeasurements } from "@/lib/records/healthHooks";

const FIELD_IDS: Record<(typeof MEASUREMENT_FIELD_ORDER)[number], string> = {
  date: "measurement-date",
  measuredBy: "measurement-by",
  left: "measurement-left",
  right: "measurement-right",
  unit: "measurement-unit",
  note: "measurement-note",
};

type MeasurementFormProps = {
  today: string;
  kinds: readonly MeasurementKindOut[];
  editing: MeasurementOut | null;
  onSaved: () => void;
  onCancel: () => void;
};

/** One dated measurement: who measured, the kind, a left and a right value, the unit, a note. */
function MeasurementEditor({ today, kinds, editing, onSaved, onCancel }: MeasurementFormProps) {
  const [form, setForm] = useState<MeasurementForm>(() => (editing ? measurementFormFrom(editing) : emptyMeasurementForm(today, kinds)));
  const [errors, setErrors] = useState<MeasurementFormErrors>({});
  const create = useMutation(createMeasurement, SAVE_ERROR);
  const replace = useMutation(updateMeasurement, SAVE_ERROR);
  const save = editing ? replace : create;
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  function update<K extends keyof MeasurementForm>(key: K, value: MeasurementForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    save.clearError();
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const found = validateMeasurementForm(form, today);
    setErrors(found);
    const first = MEASUREMENT_FIELD_ORDER.find((key) => found[key]);
    if (first) {
      document.getElementById(FIELD_IDS[first])?.focus();
      return;
    }
    const body = toMeasurementIn(form);
    const saved = editing ? await replace.run(editing.id, body) : await create.run(body);
    if (saved) onSaved();
  }

  const kindOptions = [
    ...kinds.map((kind) => ({ value: kind.id, label: kind.label })),
    ...(editing && !kinds.some((kind) => kind.id === editing.kind) ? [{ value: editing.kind, label: editing.kind_label }] : []),
  ];

  return (
    <form noValidate onSubmit={(event) => void handleSubmit(event)} aria-labelledby="measurement-form-heading" className="flex flex-col gap-4" data-testid="measurement-form">
      <h3 id="measurement-form-heading" ref={headingRef} tabIndex={-1} className="text-base font-bold">
        {editing ? EDIT_MEASUREMENT_HEADING : NEW_MEASUREMENT_HEADING}
      </h3>
      <div className="flex flex-col gap-4 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-10">
        <Input
          id={FIELD_IDS.date}
          type="date"
          label={MEASURED_ON_LABEL}
          max={today || undefined}
          value={form.date}
          error={errors.date}
          onChange={(event) => update("date", event.target.value)}
        />
        <Input
          id={FIELD_IDS.measuredBy}
          label={MEASURED_BY_LABEL}
          optional
          maxLength={MEASURED_BY_MAX}
          autoComplete="off"
          value={form.measuredBy}
          error={errors.measuredBy}
          onChange={(event) => update("measuredBy", event.target.value)}
        />
        <Select
          id="measurement-kind"
          label={KIND_LABEL}
          options={kindOptions}
          value={form.kind}
          onChange={(event) => {
            const kind = event.target.value as MeasurementKind;
            setForm((current) => withKind(current, kind, kinds));
            save.clearError();
          }}
        />
        <Input
          id={FIELD_IDS.unit}
          label={UNIT_LABEL}
          maxLength={UNIT_MAX}
          autoComplete="off"
          autoCapitalize="none"
          value={form.unit}
          error={errors.unit}
          onChange={(event) => update("unit", event.target.value)}
        />
      </div>
      <fieldset className="flex flex-col gap-2" aria-describedby="measurement-values-hint">
        <legend className="text-sm font-medium">{VALUES_LEGEND}</legend>
        <p id="measurement-values-hint" className="text-sm text-muted">
          {VALUES_HINT}
        </p>
        <div className="grid grid-cols-2 items-start gap-x-6 lg:gap-x-10">
          <Input id={FIELD_IDS.left} inputMode="decimal" autoComplete="off" label={LEFT_LABEL} value={form.left} error={errors.left} onChange={(event) => update("left", event.target.value)} />
          <Input id={FIELD_IDS.right} inputMode="decimal" autoComplete="off" label={RIGHT_LABEL} value={form.right} error={errors.right} onChange={(event) => update("right", event.target.value)} />
        </div>
      </fieldset>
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
 * "Measurements" on `/records`: the athlete's own values, grouped by kind, each kind oldest to
 * newest with left and right side by side. Shown exactly as entered: no chart, no colour, no
 * threshold or band, and nothing computed from the two sides. For every athlete, minors
 * included; nobody else can read these.
 */
export function MeasurementsSection({ today }: { today: string }) {
  const measurements = useMeasurements();
  const kinds = useMeasurementKinds();
  const [open, setOpen] = useState<MeasurementOut | "new" | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const remove = useMutation(deleteMeasurement, DELETE_ERROR);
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
      measurements.reload();
    }
  }

  async function handleDelete(id: string) {
    const done = await remove.run(id);
    if (done === null) return;
    setConfirming(null);
    setMessage(DELETED_MESSAGE);
    measurements.reload();
    addRef.current?.focus();
  }

  const kindList = kinds.data?.kinds ?? [];
  const groups = groupMeasurements(measurements.data?.items ?? [], kindList);

  return (
    <section aria-labelledby="measurements-heading" className="flex flex-col gap-3 border-t border-border/70 pt-5" data-testid="measurements">
      <h2 id="measurements-heading" className="text-lg font-bold">
        {MEASUREMENTS_HEADING}
      </h2>
      <p className="text-sm text-muted" data-testid="measurements-note">
        {MEASUREMENTS_NOTE}
      </p>
      {open !== null && kinds.data ? (
        <MeasurementEditor key={open === "new" ? "new" : open.id} today={today} kinds={kindList} editing={open === "new" ? null : open} onSaved={() => close(true)} onCancel={() => close(false)} />
      ) : (
        <div>
          <Button
            ref={addRef}
            disabled={!kinds.data}
            onClick={() => {
              setMessage(null);
              setConfirming(null);
              setOpen("new");
            }}
          >
            {ADD_MEASUREMENT_LABEL}
          </Button>
        </div>
      )}
      <p role="status" className="text-sm text-muted">
        {message}
      </p>
      {measurements.loading && !measurements.data ? <Spinner label="Fetching your measurements" /> : null}
      {measurements.error ? <ErrorMessage>{measurements.error}</ErrorMessage> : null}
      {kinds.error ? <ErrorMessage>{kinds.error}</ErrorMessage> : null}
      {measurements.data && groups.length === 0 ? <p className="text-sm text-muted">{MEASUREMENTS_EMPTY}</p> : null}
      {groups.length > 0 ? (
        <div className="flex flex-col gap-5 lg:grid lg:grid-cols-2 lg:items-start lg:gap-x-10">
          {groups.map((group) => {
            const headingId = `measurement-kind-${group.kind}`;
            return (
              <div key={group.kind} className="flex flex-col" data-testid="measurement-group" data-kind={group.kind}>
                <h3 id={headingId} className="text-base font-bold">
                  {group.label}
                </h3>
                <ul aria-labelledby={headingId} className="flex flex-col">
                  {group.items.map((item) => (
                    <li key={item.id} className="flex flex-col gap-1 border-b border-border/70 py-3" data-testid="measurement-row">
                      <p className="text-xs text-muted">{measuredLine(item.date, item.measured_by)}</p>
                      <p className="text-sm tabular-nums" data-testid="measurement-sides">
                        {sidesLine(item.left_value, item.right_value, item.unit)}
                      </p>
                      {item.note ? <p className="text-sm text-muted">{item.note}</p> : null}
                      {confirming === item.id ? (
                        <div role="group" aria-label={DELETE_MEASUREMENT_QUESTION} className="flex flex-wrap items-center gap-2">
                          <span className="text-sm">{DELETE_MEASUREMENT_QUESTION}</span>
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
                            aria-label={editMeasurementName(item.kind_label, item.date)}
                            disabled={!kinds.data}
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
                            aria-label={deleteMeasurementName(item.kind_label, item.date)}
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
              </div>
            );
          })}
        </div>
      ) : null}
    </section>
  );
}
