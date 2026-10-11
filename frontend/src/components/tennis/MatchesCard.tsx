"use client";

import { useState } from "react";
import { Button, Card, ErrorMessage } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { createMatch, deleteMatch, patchMatch } from "@/lib/api/endpoints";
import type { MatchOut, Surface } from "@/lib/api/types";
import { hasErrors } from "@/lib/session/activityForm";
import {
  ADD_MATCH_LABEL,
  DELETE_MATCH_LABEL,
  MATCHES_HEADING,
  MATCHES_NOTE,
  MATCH_DELETE_ERROR,
  MATCH_SAVE_ERROR,
  NO_MATCHES_MESSAGE,
  SAVE_MATCH_LABEL,
  TOO_MANY_MATCHES_MESSAGE,
} from "@/lib/tennis/copy";
import {
  MAX_MATCHES_PER_SESSION,
  emptyMatchForm,
  formToMatchIn,
  matchDiff,
  matchToForm,
  summarizeMatch,
  validateMatchForm,
  type MatchForm,
  type MatchFormErrors,
} from "@/lib/tennis/matchForm";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";
import { MatchFields } from "./MatchFields";

type MatchesCardProps = {
  sessionId: string;
  matches: readonly MatchOut[];
  sessionSurface: Surface | null;
  /** Re-fetches the session after a create, edit or delete. */
  onChanged: () => Promise<unknown> | void;
};

/** What is being edited: a stored match by id, or a new one. */
type Editing = { id: string | "new"; form: MatchForm; errors: MatchFormErrors };

function describeSaveError(error: unknown): string {
  if (isApiError(error)) return error.code === "too_many_matches" ? TOO_MANY_MATCHES_MESSAGE : error.message;
  return MATCH_SAVE_ERROR;
}

/**
 * The session's matches (session detail): one summary line each, "Edit" (`PATCH /matches/{id}`),
 * "Delete match" with a confirmation (`DELETE /matches/{id}`) and "Add a match"
 * (`POST /sessions/{id}/matches`). A match carries no load number and changes no estimate.
 */
export function MatchesCard({ sessionId, matches, sessionSurface, onChanged }: MatchesCardProps) {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [editing, setEditing] = useState<Editing | null>(null);
  const [confirmingDelete, setConfirmingDelete] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const full = matches.length >= MAX_MATCHES_PER_SESSION;

  function startEdit(match: MatchOut | null) {
    setError(null);
    setConfirmingDelete(null);
    setEditing(match ? { id: match.id, form: matchToForm(match), errors: {} } : { id: "new", form: emptyMatchForm(), errors: {} });
  }

  async function save() {
    if (!editing) return;
    const errors = validateMatchForm(editing.form);
    if (hasErrors(errors)) {
      setEditing({ ...editing, errors });
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (editing.id === "new") {
        await createMatch(sessionId, formToMatchIn(editing.form));
      } else {
        const stored = matches.find((match) => match.id === editing.id);
        const patch = stored ? matchDiff(stored, editing.form) : {};
        if (Object.keys(patch).length > 0) await patchMatch(editing.id, patch);
      }
    } catch (cause) {
      setBusy(false);
      if (redirectIfUnauthorized(cause)) return;
      setError(describeSaveError(cause));
      return;
    }
    await onChanged();
    setBusy(false);
    setEditing(null);
  }

  async function remove(id: string) {
    setBusy(true);
    setError(null);
    try {
      await deleteMatch(id);
    } catch (cause) {
      setBusy(false);
      if (redirectIfUnauthorized(cause)) return;
      setError(isApiError(cause) ? cause.message : MATCH_DELETE_ERROR);
      return;
    }
    await onChanged();
    setBusy(false);
    setConfirmingDelete(null);
  }

  function fields(idPrefix: string) {
    if (!editing) return null;
    return (
      <div className="flex flex-col gap-3">
        <MatchFields
          idPrefix={idPrefix}
          form={editing.form}
          errors={editing.errors}
          sessionSurface={sessionSurface}
          disabled={busy}
          onChange={(patch) => setEditing({ ...editing, form: { ...editing.form, ...patch } })}
        />
        <div className="flex gap-2">
          <Button variant="secondary" disabled={busy} onClick={() => setEditing(null)}>
            Cancel
          </Button>
          <Button className="flex-1" loading={busy} onClick={() => void save()}>
            {SAVE_MATCH_LABEL}
          </Button>
        </div>
      </div>
    );
  }

  return (
    <Card as="section" aria-labelledby="session-matches-heading" className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id="session-matches-heading" className="text-lg font-semibold">
          {MATCHES_HEADING}
        </h2>
        <p className="text-sm text-muted">{MATCHES_NOTE}</p>
      </div>
      {matches.length === 0 && editing?.id !== "new" ? <p className="text-sm text-muted">{NO_MATCHES_MESSAGE}</p> : null}
      {matches.length > 0 ? (
        <ol className="flex flex-col gap-2" aria-label={MATCHES_HEADING}>
          {matches.map((match, index) => {
            const label = `match ${String(index + 1)}`;
            return (
              <li key={match.id} className="flex flex-col gap-2 rounded-chip border border-border p-3" data-testid="match-row">
                {editing?.id === match.id ? (
                  fields(`detail-match-${match.id}`)
                ) : (
                  <>
                    <p className="text-sm font-medium" data-testid="match-summary">
                      {summarizeMatch(match, sessionSurface)}
                    </p>
                    {confirmingDelete === match.id ? (
                      <div className="flex flex-wrap items-center gap-2">
                        <p className="text-sm">Delete this match?</p>
                        <Button variant="secondary" disabled={busy} onClick={() => setConfirmingDelete(null)}>
                          Keep it
                        </Button>
                        <Button variant="secondary" className="text-error" loading={busy} onClick={() => void remove(match.id)}>
                          Yes, delete
                        </Button>
                      </div>
                    ) : (
                      <div className="flex gap-1">
                        <Button variant="ghost" className="px-2 text-sm" disabled={busy || editing !== null} aria-label={`Edit ${label}`} onClick={() => startEdit(match)}>
                          Edit
                        </Button>
                        <Button
                          variant="ghost"
                          className="px-2 text-sm"
                          disabled={busy || editing !== null}
                          aria-label={`${DELETE_MATCH_LABEL} ${String(index + 1)}`}
                          onClick={() => setConfirmingDelete(match.id)}
                        >
                          Delete
                        </Button>
                      </div>
                    )}
                  </>
                )}
              </li>
            );
          })}
        </ol>
      ) : null}
      {editing?.id === "new" ? <div className="rounded-chip border border-border p-3">{fields("detail-match-new")}</div> : null}
      {error ? <ErrorMessage>{error}</ErrorMessage> : null}
      {editing === null ? (
        full ? (
          <p className="text-sm text-muted">{TOO_MANY_MATCHES_MESSAGE}</p>
        ) : (
          <Button variant="secondary" disabled={busy} onClick={() => startEdit(null)}>
            {ADD_MATCH_LABEL}
          </Button>
        )
      ) : null}
    </Card>
  );
}
