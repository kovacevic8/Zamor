"use client";

import { useState, type FormEvent } from "react";
import { Sheet } from "@/components/load/Sheet";
import { Button, ChoiceGroup, ErrorMessage, Input, RatingGroup, TextArea, focusChoiceGroup } from "@/components/ui";
import {
  NOTE_MAX_CHARS,
  SEVERITY_HINT,
  SEVERITY_MAX,
  SEVERITY_MIN,
  SORENESS_KIND_LABELS,
} from "@/lib/phase3/copy";
import type { SorenessCreateRequest, SorenessKind } from "@/lib/phase3/types";
import { PRIVATE_UNLESS_SHARED } from "@/lib/sharing/copy";

type SorenessSheetProps = {
  regionId: string;
  regionName: string;
  /** Default for the date field (today); the field accepts nothing later than `maxDate`. */
  defaultDate: string;
  maxDate: string;
  saving: boolean;
  error: string | null;
  onClose: () => void;
  onSubmit: (body: SorenessCreateRequest) => void;
};

export const SORENESS_SHEET_TITLE = "Log soreness or pain";
export const LOG_IT_LABEL = "Log it";
export const SORENESS_KIND_LABEL = "What is it?";
export const SEVERITY_LABEL = "How much?";
export const SORENESS_INCOMPLETE_MESSAGE = "Choose soreness or pain and a number to log it.";
/** The static line under "What is it?" (safety review): when to pick Pain. */
export const SORENESS_KIND_HINT = "Choose Pain for anything sharp, unusual, or that isn't easing.";

const KIND_OPTIONS: ReadonlyArray<{ value: SorenessKind; label: string }> = [
  { value: "soreness", label: SORENESS_KIND_LABELS.soreness },
  { value: "pain", label: SORENESS_KIND_LABELS.pain },
];

/**
 * The sheet behind the body map's log mode: kind (Soreness / Pain), severity 0-10 with the
 * number printed, the date and an optional note, then "Log it". The server answers with the
 * entry and its guidance; this sheet only collects the athlete's own rating.
 */
export function SorenessSheet({ regionId, regionName, defaultDate, maxDate, saving, error, onClose, onSubmit }: SorenessSheetProps) {
  const [kind, setKind] = useState<SorenessKind | null>(null);
  const [severity, setSeverity] = useState<number | null>(null);
  const [date, setDate] = useState(defaultDate);
  const [note, setNote] = useState("");
  const [incomplete, setIncomplete] = useState(false);

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (kind === null || severity === null) {
      setIncomplete(true);
      focusChoiceGroup(kind === null ? "soreness-kind" : "soreness-severity");
      return;
    }
    setIncomplete(false);
    const trimmed = note.trim();
    onSubmit({ date, region_id: regionId, severity, kind, note: trimmed.length > 0 ? trimmed : null });
  }

  return (
    <Sheet open title={SORENESS_SHEET_TITLE} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        <p className="text-sm text-muted">
          For your <span className="font-semibold text-foreground">{regionName.toLowerCase()}</span>. {PRIVATE_UNLESS_SHARED}
        </p>
        <ChoiceGroup idPrefix="soreness-kind" label={SORENESS_KIND_LABEL} hint={SORENESS_KIND_HINT} options={KIND_OPTIONS} value={kind} disabled={saving} onChange={setKind} />
        <RatingGroup
          idPrefix="soreness-severity"
          label={SEVERITY_LABEL}
          hint={SEVERITY_HINT}
          min={SEVERITY_MIN}
          max={SEVERITY_MAX}
          value={severity}
          disabled={saving}
          onChange={setSeverity}
        />
        <Input
          id="soreness-date"
          name="date"
          type="date"
          label="Date"
          value={date}
          max={maxDate}
          disabled={saving}
          onChange={(event) => setDate(event.target.value)}
        />
        <TextArea
          id="soreness-note"
          name="note"
          label="Note"
          optional
          rows={2}
          maxLength={NOTE_MAX_CHARS}
          value={note}
          disabled={saving}
          onChange={(event) => setNote(event.target.value)}
          className="min-h-16"
        />
        {incomplete ? (
          <p role="alert" className="text-sm text-muted">
            {SORENESS_INCOMPLETE_MESSAGE}
          </p>
        ) : null}
        {error ? <ErrorMessage>{error}</ErrorMessage> : null}
        <Button type="submit" fullWidth loading={saving}>
          {LOG_IT_LABEL}
        </Button>
      </form>
    </Sheet>
  );
}
