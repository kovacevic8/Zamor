"use client";

import { useId, useState, type FormEvent } from "react";
import { Sheet } from "@/components/load/Sheet";
import { Button, Chip, ChoiceGroup, ErrorMessage, Input, TextArea, focusChoiceGroup } from "@/components/ui";
import type { IllnessNoteIn, IllnessNoteOut, IllnessOptionsResponse, IllnessSymptom, IllnessTrained } from "@/lib/api/types";
import {
  ILLNESS_DATE_LABEL,
  ILLNESS_DATE_MESSAGE,
  ILLNESS_INCOMPLETE_MESSAGE,
  ILLNESS_NOTE_LABEL,
  ILLNESS_NOTE_MAX_CHARS,
  ILLNESS_PRIVATE_LINE,
  ILLNESS_SAVE_LABEL,
  ILLNESS_SHEET_TITLE,
  ILLNESS_SYMPTOMS_HINT,
  ILLNESS_SYMPTOMS_LABEL,
  ILLNESS_TRAINED_LABEL,
} from "@/lib/recovery/illnessCopy";

type IllnessSheetProps = {
  /** The symptoms and training answers with the server's labels (`GET /illness-log/options`). */
  options: IllnessOptionsResponse;
  /** The note being edited; omitted for a new one. */
  initial?: IllnessNoteOut | null;
  /** Default for the date field (today); the field accepts nothing later than `maxDate`. */
  defaultDate: string;
  maxDate: string;
  saving: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (body: IllnessNoteIn) => void;
};

/**
 * The form behind "Add an illness note": the date, the symptoms as ticks, whether the athlete
 * trained and an optional note. Every option label is the server's. It records what the athlete
 * ticked and nothing else; the server answers with the note and its guidance.
 */
export function IllnessSheet({ options, initial = null, defaultDate, maxDate, saving, error, onClose, onSubmit }: IllnessSheetProps) {
  const [date, setDate] = useState(initial?.date ?? defaultDate);
  const [symptoms, setSymptoms] = useState<ReadonlySet<string>>(() => new Set(initial?.symptoms ?? []));
  const [trained, setTrained] = useState<IllnessTrained | null>(initial?.trained ?? null);
  const [note, setNote] = useState(initial?.note ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const symptomsLabelId = useId();
  const symptomsHintId = useId();
  const trainedOptions = options.trained.map((option) => ({ value: option.id as IllnessTrained, label: option.label }));

  function toggle(id: string) {
    setSymptoms((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (date === "" || date > maxDate) {
      setProblem(ILLNESS_DATE_MESSAGE);
      document.getElementById("illness-date")?.focus();
      return;
    }
    // In the server's order, so the request reads like the stored note.
    const ticked = options.symptoms.filter((option) => symptoms.has(option.id)).map((option) => option.id as IllnessSymptom);
    if (ticked.length === 0 || trained === null) {
      setProblem(ILLNESS_INCOMPLETE_MESSAGE);
      if (ticked.length === 0) document.querySelector<HTMLElement>('[data-testid="illness-symptoms-group"] button')?.focus();
      else focusChoiceGroup("illness-trained");
      return;
    }
    setProblem(null);
    const trimmed = note.trim();
    onSubmit({ date, symptoms: ticked, trained, note: trimmed.length > 0 ? trimmed : null });
  }

  return (
    <Sheet open title={ILLNESS_SHEET_TITLE} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        <p className="text-sm text-muted">{ILLNESS_PRIVATE_LINE}</p>
        <Input
          id="illness-date"
          name="date"
          type="date"
          label={ILLNESS_DATE_LABEL}
          value={date}
          max={maxDate}
          disabled={saving}
          onChange={(event) => setDate(event.target.value)}
        />
        <div className="flex flex-col gap-1.5">
          <span id={symptomsLabelId} className="text-sm font-medium">
            {ILLNESS_SYMPTOMS_LABEL}
          </span>
          <div role="group" aria-labelledby={symptomsLabelId} aria-describedby={symptomsHintId} className="flex flex-wrap gap-2" data-testid="illness-symptoms-group">
            {options.symptoms.map((option) => (
              <Chip key={option.id} selected={symptoms.has(option.id)} disabled={saving} onClick={() => toggle(option.id)}>
                {option.label}
              </Chip>
            ))}
          </div>
          <p id={symptomsHintId} className="text-xs text-muted">
            {ILLNESS_SYMPTOMS_HINT}
          </p>
        </div>
        <ChoiceGroup idPrefix="illness-trained" label={ILLNESS_TRAINED_LABEL} options={trainedOptions} value={trained} disabled={saving} onChange={setTrained} />
        <TextArea
          id="illness-note"
          name="note"
          label={ILLNESS_NOTE_LABEL}
          optional
          rows={2}
          maxLength={ILLNESS_NOTE_MAX_CHARS}
          value={note}
          disabled={saving}
          onChange={(event) => setNote(event.target.value)}
          className="min-h-16"
        />
        {problem ? (
          <p role="alert" className="text-sm text-muted">
            {problem}
          </p>
        ) : null}
        {error ? <ErrorMessage>{error}</ErrorMessage> : null}
        <Button type="submit" fullWidth loading={saving}>
          {ILLNESS_SAVE_LABEL}
        </Button>
      </form>
    </Sheet>
  );
}
