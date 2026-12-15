"use client";

import { Button } from "@/components/ui";
import type { MatchDetail, MatchIn, Surface } from "@/lib/api/types";
import { hasErrors } from "@/lib/session/activityForm";
import {
  ADD_MATCH_LABEL,
  MATCHES_HEADING,
  REMOVE_MATCH_LABEL,
  TOO_MANY_MATCHES_MESSAGE,
} from "@/lib/tennis/copy";
import {
  MAX_MATCHES_PER_SESSION,
  buildMatchDetails,
  emptyMatchForm,
  formToMatchCreate,
  formToMatchIn,
  matchToForm,
  summarizeMatch,
  validateMatchForm,
  type MatchForm,
  type MatchFormErrors,
} from "@/lib/tennis/matchForm";
import { MatchFields } from "./MatchFields";

/** One match of a draft, with a client-side key and whether its fields are open. */
export type MatchDraft = { key: string; form: MatchForm; open: boolean; errors: MatchFormErrors };

let matchKeyCounter = 0;

function nextMatchKey(): string {
  matchKeyCounter += 1;
  return `draft-match-${String(matchKeyCounter)}`;
}

/** The parser's proposed matches (`ParseResponse.extras.matches`) as drafts; invalid ones start open. */
export function toMatchDrafts(matches: readonly MatchIn[] | null | undefined): MatchDraft[] {
  return (matches ?? []).map((match) => {
    const form = matchToForm(match);
    const errors = validateMatchForm(form);
    return { key: nextMatchKey(), form, open: hasErrors(errors), errors: {} };
  });
}

/** Validates every draft; returns the drafts with their errors (open when invalid) and whether all passed. */
export function validateMatchDrafts(drafts: readonly MatchDraft[]): { drafts: MatchDraft[]; ok: boolean } {
  let ok = true;
  const next = drafts.map((draft) => {
    const errors = validateMatchForm(draft.form);
    if (hasErrors(errors)) ok = false;
    return { ...draft, errors, open: draft.open || hasErrors(errors) };
  });
  return { drafts: next, ok };
}

/** The drafts as `SessionExtras.matches` (validate first). */
export function draftsToMatches(drafts: readonly MatchDraft[]): MatchIn[] {
  return drafts.map((draft) => formToMatchIn(draft.form));
}

/**
 * The drafts' hand-entered detail as `SessionCreateRequest.match_details` (validate first);
 * null when no draft has any.
 */
export function draftsToMatchDetails(drafts: readonly MatchDraft[]): MatchDetail[] | null {
  return buildMatchDetails(drafts.map((draft) => draft.form));
}

type MatchesEditorProps = {
  idPrefix: string;
  drafts: MatchDraft[];
  onChange: (drafts: MatchDraft[]) => void;
  sessionSurface: Surface | null;
  disabled?: boolean;
};

/**
 * The Matches card of "Decode session": the parser's proposed matches (if any) and any the
 * athlete adds, each a one-line summary with "Edit" and "Remove", or its fields while open.
 * Nothing is sent until the session is saved (`SessionCreateRequest.extras.matches`, with the
 * hand-entered detail beside it in `match_details`).
 */
export function MatchesEditor({ idPrefix, drafts, onChange, sessionSurface, disabled = false }: MatchesEditorProps) {
  const full = drafts.length >= MAX_MATCHES_PER_SESSION;

  function update(index: number, patch: Partial<MatchDraft>) {
    onChange(drafts.map((draft, i) => (i === index ? { ...draft, ...patch } : draft)));
  }

  function done(index: number) {
    const draft = drafts[index];
    if (!draft) return;
    const errors = validateMatchForm(draft.form);
    update(index, { errors, open: hasErrors(errors) });
  }

  return (
    <section aria-labelledby={`${idPrefix}-heading`} className="flex flex-col gap-3 rounded-card bg-surface p-4 shadow-card">
      <h2 id={`${idPrefix}-heading`} className="text-lg font-bold">
        {MATCHES_HEADING}
      </h2>
      {drafts.length > 0 ? (
        <ol className="flex flex-col gap-3" aria-label={MATCHES_HEADING}>
          {drafts.map((draft, index) => {
            const label = `Match ${String(index + 1)}`;
            return (
              <li key={draft.key} className="flex flex-col gap-2 rounded-chip border border-border p-3" data-testid="match-draft">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="text-sm font-semibold">{label}</p>
                  <div className="flex gap-1">
                    {!draft.open ? (
                      <Button variant="ghost" className="px-2 text-sm" disabled={disabled} aria-label={`Edit ${label.toLowerCase()}`} onClick={() => update(index, { open: true })}>
                        Edit
                      </Button>
                    ) : null}
                    <Button
                      variant="ghost"
                      className="px-2 text-sm"
                      disabled={disabled}
                      aria-label={`${REMOVE_MATCH_LABEL} ${String(index + 1)}`}
                      onClick={() => onChange(drafts.filter((_, i) => i !== index))}
                    >
                      Remove
                    </Button>
                  </div>
                </div>
                {draft.open ? (
                  <>
                    <MatchFields
                      idPrefix={`${idPrefix}-${String(index)}`}
                      form={draft.form}
                      errors={draft.errors}
                      sessionSurface={sessionSurface}
                      disabled={disabled}
                      onChange={(patch) => update(index, { form: { ...draft.form, ...patch } })}
                    />
                    <Button variant="secondary" disabled={disabled} onClick={() => done(index)}>
                      Done
                    </Button>
                  </>
                ) : (
                  <p className="text-sm" data-testid="match-summary">
                    {summarizeMatch(formToMatchCreate(draft.form), sessionSurface)}
                  </p>
                )}
              </li>
            );
          })}
        </ol>
      ) : null}
      {full ? (
        <p className="text-sm text-muted">{TOO_MANY_MATCHES_MESSAGE}</p>
      ) : (
        <Button
          variant="secondary"
          disabled={disabled}
          onClick={() => onChange([...drafts, { key: nextMatchKey(), form: emptyMatchForm(), open: true, errors: {} }])}
        >
          {ADD_MATCH_LABEL}
        </Button>
      )}
    </section>
  );
}
