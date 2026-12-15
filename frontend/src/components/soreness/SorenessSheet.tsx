"use client";

import { useState, type FormEvent } from "react";
import { Sheet } from "@/components/load/Sheet";
import { Button, ChoiceGroup, ErrorMessage, Input, RatingGroup, Select, Spinner, TextArea, focusChoiceGroup } from "@/components/ui";
import {
  NOTE_MAX_CHARS,
  SEVERITY_HINT,
  SEVERITY_MAX,
  SEVERITY_MIN,
  SORENESS_KIND_LABELS,
} from "@/lib/phase3/copy";
import type {
  BodyAreasResponse,
  SafetyNote as SafetyNoteData,
  SorenessCreateRequest,
  SorenessFlag,
  SorenessKind,
  SorenessParticipation,
  SorenessSide,
} from "@/lib/phase3/types";
import { PRIVATE_UNLESS_SHARED } from "@/lib/sharing/copy";
import { SafetyNote } from "./SafetyNote";

type SorenessSheetProps = {
  /** `GET /soreness/areas`: the 18 body areas, sides, training answers and ticks with their labels. Null while loading. */
  options: BodyAreasResponse | null;
  /** The fetch error for `options`, with a retry. */
  optionsError?: string | null;
  onRetryOptions?: () => void;
  /** `GET /safety-info` items: the head note shows with the head area, the standing note is a disclosure. */
  safetyNotes?: readonly SafetyNoteData[];
  /** Pre-selected body area id, when the sheet is opened for one. */
  defaultArea?: string | null;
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
export const AREA_LABEL = "Where?";
export const AREA_PLACEHOLDER = "Choose a body area";
export const SIDE_LABEL = "Which side?";
export const SORENESS_KIND_LABEL = "What is it?";
export const SEVERITY_LABEL = "How much?";
export const PARTICIPATION_LABEL = "Did it change your training?";
export const FLAGS_LEGEND = "Anything else?";
export const FLAGS_HINT = "Optional. Tick what applies.";
export const SORENESS_INCOMPLETE_MESSAGE = "Choose a body area, soreness or pain, and a number to log it.";
/** The static line under "What is it?" (safety review): when to pick Pain. */
export const SORENESS_KIND_HINT = "Choose Pain for anything sharp, unusual, or that isn't easing.";
export const HEAD_AREA_ID = "head";

const KIND_OPTIONS: ReadonlyArray<{ value: SorenessKind; label: string }> = [
  { value: "soreness", label: SORENESS_KIND_LABELS.soreness },
  { value: "pain", label: SORENESS_KIND_LABELS.pain },
];

/**
 * The pain log's entry sheet (docs/DESIGN.md 16.20): a plain list of the 18 body areas, the
 * side, the kind (Soreness / Pain), 0 to 10 with the number printed, "Did it change your
 * training?", optional ticks, the date and an optional note. Every option label is the API's
 * (`GET /soreness/areas`). Choosing the head shows the API's head note; the API's standing note
 * about symptoms during exercise is a disclosure at the foot of the sheet. The server answers
 * with the entry and its guidance; this sheet only collects what the athlete says.
 */
export function SorenessSheet({ options, optionsError, onRetryOptions, safetyNotes = [], defaultArea = null, defaultDate, maxDate, saving, error, onClose, onSubmit }: SorenessSheetProps) {
  const [area, setArea] = useState<string>(defaultArea ?? "");
  const [side, setSide] = useState<SorenessSide | null>(null);
  const [kind, setKind] = useState<SorenessKind | null>(null);
  const [severity, setSeverity] = useState<number | null>(null);
  const [participation, setParticipation] = useState<SorenessParticipation | null>(null);
  const [flags, setFlags] = useState<readonly SorenessFlag[]>([]);
  const [date, setDate] = useState(defaultDate);
  const [note, setNote] = useState("");
  const [incomplete, setIncomplete] = useState(false);

  const headNote = safetyNotes.find((item) => item.shown_when === "area_head");
  const standingNotes = safetyNotes.filter((item) => item.shown_when === "always");

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (area === "" || kind === null || severity === null) {
      setIncomplete(true);
      if (area === "") document.getElementById("soreness-area")?.focus();
      else focusChoiceGroup(kind === null ? "soreness-kind" : "soreness-severity");
      return;
    }
    setIncomplete(false);
    const trimmed = note.trim();
    onSubmit({ date, area, side, severity, kind, participation, flags: (options?.flags ?? []).map((item) => item.id as SorenessFlag).filter((flag) => flags.includes(flag)), note: trimmed.length > 0 ? trimmed : null });
  }

  return (
    <Sheet open title={SORENESS_SHEET_TITLE} onClose={onClose}>
      <form noValidate onSubmit={handleSubmit} className="flex flex-col gap-4">
        <p className="text-sm text-muted">{PRIVATE_UNLESS_SHARED}</p>
        {options === null && !optionsError ? (
          <div className="flex justify-center py-2">
            <Spinner label="Fetching the body areas" />
          </div>
        ) : null}
        {optionsError ? (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <ErrorMessage className="flex-1">{optionsError}</ErrorMessage>
            {onRetryOptions ? (
              <Button variant="secondary" className="text-sm" onClick={onRetryOptions}>
                Try again
              </Button>
            ) : null}
          </div>
        ) : null}
        {options ? (
          <>
            <Select
              id="soreness-area"
              name="area"
              label={AREA_LABEL}
              value={area}
              disabled={saving}
              onChange={(event) => {
                setIncomplete(false);
                setArea(event.target.value);
              }}
              options={[{ value: "", label: AREA_PLACEHOLDER }, ...options.areas.map((item) => ({ value: item.id, label: item.name }))]}
            />
            {area === HEAD_AREA_ID && headNote ? <SafetyNote note={headNote} /> : null}
            <ChoiceGroup
              idPrefix="soreness-side"
              label={SIDE_LABEL}
              options={options.sides.map((item) => ({ value: item.id as SorenessSide, label: item.label }))}
              value={side}
              disabled={saving}
              onChange={setSide}
            />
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
            <ChoiceGroup
              idPrefix="soreness-participation"
              label={PARTICIPATION_LABEL}
              options={options.participation.map((item) => ({ value: item.id as SorenessParticipation, label: item.label }))}
              value={participation}
              disabled={saving}
              onChange={setParticipation}
            />
            <fieldset className="flex flex-col gap-1" aria-describedby="soreness-flags-hint" data-testid="soreness-flags">
              <legend className="text-sm font-medium">{FLAGS_LEGEND}</legend>
              <p id="soreness-flags-hint" className="text-xs text-muted">
                {FLAGS_HINT}
              </p>
              <div className="grid grid-cols-1 gap-x-6 sm:grid-cols-2">
                {options.flags.map((item) => {
                  const flag = item.id as SorenessFlag;
                  return (
                    <label key={item.id} className="flex min-h-11 items-center gap-3 text-sm">
                      <input
                        type="checkbox"
                        className="h-5 w-5 accent-primary"
                        checked={flags.includes(flag)}
                        disabled={saving}
                        onChange={(event) => setFlags((current) => (event.target.checked ? [...current, flag] : current.filter((value) => value !== flag)))}
                      />
                      <span>{item.label}</span>
                    </label>
                  );
                })}
              </div>
            </fieldset>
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
          </>
        ) : null}
        {standingNotes.map((item) => (
          <SafetyNote key={item.id} note={item} collapsed />
        ))}
      </form>
    </Sheet>
  );
}
