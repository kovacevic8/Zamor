"use client";

/**
 * Data hooks for the illness notes (docs/API.md "Illness notes"), on the typed endpoints through
 * the shared `useLoadRequest` (`{ data, loading, error, reload }`) and `useMutation`; a 401
 * redirects to /login like every other screen. Unit tests mock the endpoints with
 * `src/test/fixtureEndpoints.ts`.
 */
import { createIllnessNote, deleteIllnessNote as deleteIllnessNoteEndpoint, getIllnessOptions, listIllnessNotes, updateIllnessNote } from "@/lib/api/endpoints";
import type { IllnessNoteIn, IllnessNoteListResponse, IllnessNoteOut, IllnessOptionsResponse } from "@/lib/api/types";
import { useLoadRequest, type AsyncState } from "@/lib/load/hooks";
import { addDays } from "@/lib/load/week";
import { useMutation } from "@/lib/phase3/hooks";
import { ILLNESS_DAYS, ILLNESS_DELETE_ERROR, ILLNESS_FETCH_ERROR, ILLNESS_OPTIONS_ERROR, ILLNESS_SAVE_ERROR } from "./illnessCopy";

const fetchNotes = (key: string) => {
  const [start = "", end = ""] = key.split("..");
  return listIllnessNotes(start, end);
};
const fetchOptions = () => getIllnessOptions();

/** `GET /illness-log` for the `ILLNESS_DAYS` days ending on `end` (null = not known yet, nothing is fetched). */
export function useIllnessNotes(end: string | null): AsyncState<IllnessNoteListResponse> {
  return useLoadRequest(end === null ? null : `${addDays(end, -(ILLNESS_DAYS - 1))}..${end}`, fetchNotes, ILLNESS_FETCH_ERROR);
}

/** `GET /illness-log/options`: the symptoms and training answers with the server's labels. */
export function useIllnessOptions(): AsyncState<IllnessOptionsResponse> {
  return useLoadRequest("illness-options", fetchOptions, ILLNESS_OPTIONS_ERROR);
}

function saveNote(id: string | null, body: IllnessNoteIn): Promise<IllnessNoteOut> {
  return id === null ? createIllnessNote(body) : updateIllnessNote(id, body);
}

/** `POST /illness-log` (id null) or `PUT /illness-log/{id}`. */
export function useSaveIllnessNote(): {
  saveIllnessNote: (id: string | null, body: IllnessNoteIn) => Promise<IllnessNoteOut | null>;
  saving: boolean;
  error: string | null;
  clearError: () => void;
} {
  const { run, busy, error, clearError } = useMutation(saveNote, ILLNESS_SAVE_ERROR);
  return { saveIllnessNote: run, saving: busy, error, clearError };
}

/** `DELETE /illness-log/{id}`; resolves to true when the note is gone. */
export function useDeleteIllnessNote(): {
  deleteIllnessNote: (id: string) => Promise<boolean>;
  deleting: boolean;
  error: string | null;
  clearError: () => void;
} {
  const { run, busy, error, clearError } = useMutation(deleteNote, ILLNESS_DELETE_ERROR);
  return { deleteIllnessNote: async (id: string) => (await run(id)) === true, deleting: busy, error, clearError };
}

async function deleteNote(id: string): Promise<true> {
  await deleteIllnessNoteEndpoint(id);
  return true;
}
