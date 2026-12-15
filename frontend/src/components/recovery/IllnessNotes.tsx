"use client";

import { useRef, useState } from "react";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import type { IllnessNoteIn, IllnessNoteListResponse, IllnessNoteOut, IllnessOptionsResponse } from "@/lib/api/types";
import type { AsyncState } from "@/lib/load/hooks";
import { dayShort } from "@/lib/load/week";
import { TRY_AGAIN } from "@/lib/recovery/copy";
import {
  ADD_ILLNESS_LABEL,
  DELETE_ILLNESS_LABEL,
  EDIT_ILLNESS_LABEL,
  ILLNESS_DELETED,
  ILLNESS_HEADING,
  ILLNESS_LIST_LABEL,
  ILLNESS_PRIVATE_LINE,
  ILLNESS_SAVED,
  NO_ILLNESS_NOTES,
  deleteIllnessLabel,
  editIllnessLabel,
} from "@/lib/recovery/illnessCopy";
import { useDeleteIllnessNote, useIllnessOptions, useSaveIllnessNote } from "@/lib/recovery/illnessHooks";
import { IllnessGuidance } from "./IllnessGuidance";
import { IllnessSheet } from "./IllnessSheet";

type IllnessNotesProps = {
  /** The notes of the last 28 days (`useIllnessNotes`), owned by the screen so the 28-day lines can mark the same days. */
  notes: AsyncState<IllnessNoteListResponse>;
  /** Today in the athlete's timezone: the default and the latest date of a note. */
  today: string;
};

type Editing = { note: IllnessNoteOut | null } | null;

function labelsOf(options: IllnessOptionsResponse | null): { symptom: (id: string) => string; trained: (id: string) => string } {
  const symptoms = new Map((options?.symptoms ?? []).map((option) => [option.id, option.label]));
  const trained = new Map((options?.trained ?? []).map((option) => [option.id, option.label]));
  // An id the options do not list is shown as sent, never reworded here.
  return { symptom: (id) => symptoms.get(id) ?? id, trained: (id) => trained.get(id) ?? id };
}

/**
 * "Illness notes" on the Recovery screen: add a note (date, symptoms, whether the athlete
 * trained, an optional note), and the notes of the last 28 days, newest first, each with edit
 * and delete. Labels and the guidance sentence with its reasons are the server's, as sent.
 * Shown with or without imported recovery values. Owner-only.
 */
export function IllnessNotes({ notes, today }: IllnessNotesProps) {
  const options = useIllnessOptions();
  const { saveIllnessNote, saving, error: saveError, clearError: clearSaveError } = useSaveIllnessNote();
  const { deleteIllnessNote, deleting, error: deleteError, clearError: clearDeleteError } = useDeleteIllnessNote();
  const [editing, setEditing] = useState<Editing>(null);
  const [savedId, setSavedId] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const addRef = useRef<HTMLButtonElement>(null);
  const labels = labelsOf(options.data);
  const items = [...(notes.data?.items ?? [])].sort((a, b) => b.date.localeCompare(a.date) || b.id.localeCompare(a.id));

  function open(note: IllnessNoteOut | null) {
    clearSaveError();
    clearDeleteError();
    setStatus("");
    setEditing({ note });
  }

  async function handleSubmit(body: IllnessNoteIn) {
    const saved = await saveIllnessNote(editing?.note?.id ?? null, body);
    if (!saved) return;
    setEditing(null);
    setSavedId(saved.id);
    setStatus(ILLNESS_SAVED);
    notes.reload();
  }

  async function handleDelete(note: IllnessNoteOut) {
    setStatus("");
    if (!(await deleteIllnessNote(note.id))) return;
    setStatus(ILLNESS_DELETED);
    notes.reload();
    // The row and its buttons are gone; keep the keyboard in the section.
    addRef.current?.focus();
  }

  return (
    <section aria-labelledby="illness-notes-heading" className="flex flex-col gap-3" data-testid="illness-notes">
      <div className="flex flex-col gap-1">
        <h2 id="illness-notes-heading" className="text-lg font-bold">
          {ILLNESS_HEADING}
        </h2>
        <p className="text-sm text-muted">{ILLNESS_PRIVATE_LINE}</p>
      </div>

      <div>
        <Button ref={addRef} disabled={!options.data} onClick={() => open(null)}>
          {ADD_ILLNESS_LABEL}
        </Button>
      </div>
      {options.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{options.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={options.reload}>
              {TRY_AGAIN}
            </Button>
          </div>
        </div>
      ) : null}

      <p role="status" className="sr-only" data-testid="illness-status">
        {status}
      </p>
      {deleteError ? <ErrorMessage>{deleteError}</ErrorMessage> : null}

      {notes.loading && !notes.data ? (
        <div className="flex justify-center py-2">
          <Spinner label="Fetching your illness notes" />
        </div>
      ) : null}
      {notes.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{notes.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={notes.reload}>
              {TRY_AGAIN}
            </Button>
          </div>
        </div>
      ) : null}

      {notes.data && items.length === 0 ? <p className="text-sm text-muted">{NO_ILLNESS_NOTES}</p> : null}
      {items.length > 0 ? (
        <ul className="flex flex-col" aria-label={ILLNESS_LIST_LABEL}>
          {items.map((note) => (
            <li key={note.id} className="flex flex-col gap-2 border-b border-border py-2" data-testid="illness-note">
              <div className="flex items-start justify-between gap-3">
                <span className="flex min-w-0 flex-col gap-0.5 text-sm">
                  <span>
                    <span className="font-semibold">{dayShort(note.date)}</span> · {note.symptoms.map(labels.symptom).join(", ")}
                  </span>
                  <span className="text-muted">
                    {labels.trained(note.trained)}
                    {note.note ? <> · {note.note}</> : null}
                  </span>
                </span>
                <span className="flex shrink-0 gap-3">
                  <Button variant="ghost" className="px-2 text-sm" aria-label={editIllnessLabel(note.date)} disabled={deleting || !options.data} onClick={() => open(note)}>
                    {EDIT_ILLNESS_LABEL}
                  </Button>
                  <Button variant="ghost" className="px-2 text-sm" aria-label={deleteIllnessLabel(note.date)} disabled={deleting} onClick={() => void handleDelete(note)}>
                    {DELETE_ILLNESS_LABEL}
                  </Button>
                </span>
              </div>
              <IllnessGuidance guidance={note.guidance} live={note.id === savedId} />
            </li>
          ))}
        </ul>
      ) : null}

      {editing && options.data ? (
        <IllnessSheet
          key={editing.note?.id ?? "new"}
          options={options.data}
          initial={editing.note}
          defaultDate={today}
          maxDate={today}
          saving={saving}
          error={saveError}
          onClose={() => setEditing(null)}
          onSubmit={(body) => void handleSubmit(body)}
        />
      ) : null}
    </section>
  );
}
