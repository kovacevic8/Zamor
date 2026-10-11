"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Card, EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import { deleteTournament, patchTournament } from "@/lib/api/endpoints";
import type { TournamentDetail } from "@/lib/api/types";
import { formatDuration } from "@/lib/format";
import { SPORT_LABELS, SURFACE_LABELS, labelFor } from "@/lib/labels";
import { dayShort } from "@/lib/load/week";
import { useMutation } from "@/lib/phase3/hooks";
import { hasErrors } from "@/lib/session/activityForm";
import { formatDateRange, formatMatchCount } from "@/lib/tennis/brief";
import {
  DELETE_TOURNAMENT_LABEL,
  EDIT_TOURNAMENT_LABEL,
  SAVE_TOURNAMENT_LABEL,
  TOURNAMENT_DELETE_CONFIRM,
  TOURNAMENT_DELETE_ERROR,
  TOURNAMENT_MATCHES_HEADING,
  TOURNAMENT_NO_MATCHES,
  TOURNAMENT_NO_SESSIONS,
  TOURNAMENT_SAVE_ERROR,
  TOURNAMENT_SESSIONS_HEADING,
} from "@/lib/tennis/copy";
import { useTournament } from "@/lib/tennis/hooks";
import { summarizeMatch } from "@/lib/tennis/matchForm";
import {
  tournamentDiff,
  tournamentToForm,
  validateTournamentForm,
  type TournamentForm,
  type TournamentFormErrors,
} from "@/lib/tennis/tournamentForm";
import { BriefCard } from "./BriefCard";
import { TournamentFormFields } from "./TournamentFormFields";

export const BACK_TO_TOURNAMENTS_LABEL = "Back to tournaments";
export const TOURNAMENTS_HREF = "/history?tab=tournaments";

const LINK_CLASS = "inline-flex min-h-11 items-center font-semibold text-primary underline-offset-2 hover:underline";

function BackLink() {
  return (
    <Link href={TOURNAMENTS_HREF} className={`-ml-1 px-1 ${LINK_CLASS}`}>
      <span aria-hidden="true">&larr;</span>&nbsp;{BACK_TO_TOURNAMENTS_LABEL}
    </Link>
  );
}

/** "Mon 12 Oct – Sun 18 Oct · Clay · Riverside Club" */
export function tournamentMeta(tournament: Pick<TournamentDetail, "start_date" | "end_date" | "surface" | "location">): string {
  return [
    formatDateRange(tournament.start_date, tournament.end_date),
    tournament.surface ? SURFACE_LABELS[tournament.surface] : null,
    tournament.location,
  ]
    .filter(Boolean)
    .join(" · ");
}

/**
 * `/tournaments/[id]`: dates, surface and location (editable), the deterministic brief, the
 * matches in the tournament (linked, or unlinked in its dates; a multi-match day lists each) and
 * the sessions in its dates, each linking to the session. Delete keeps the matches with their
 * sessions.
 */
export function TournamentDetailScreen({ id }: { id: string }) {
  const router = useRouter();
  const tournament = useTournament(id);
  const update = useMutation(patchTournament, TOURNAMENT_SAVE_ERROR);
  const remove = useMutation(deleteTournament, TOURNAMENT_DELETE_ERROR);
  const [form, setForm] = useState<TournamentForm | null>(null);
  const [errors, setErrors] = useState<TournamentFormErrors>({});
  const [confirmingDelete, setConfirmingDelete] = useState(false);

  if (tournament.loading) {
    return (
      <div className="flex justify-center py-10">
        <Spinner label="Fetching tournament" />
      </div>
    );
  }

  if (tournament.error || !tournament.data) {
    const notFound = tournament.error !== null && /not found/i.test(tournament.error);
    return (
      <div className="flex flex-col gap-4">
        <BackLink />
        {notFound ? (
          <EmptyState title="We couldn't find that tournament" description="It may have been deleted, or the link is out of date." />
        ) : (
          <>
            <ErrorMessage>{tournament.error ?? "Couldn't fetch this tournament."}</ErrorMessage>
            <Button variant="secondary" onClick={tournament.reload}>
              Try again
            </Button>
          </>
        )}
      </div>
    );
  }

  const detail = tournament.data;

  async function save() {
    if (!form) return;
    const next = validateTournamentForm(form);
    setErrors(next);
    if (hasErrors(next)) return;
    const patch = tournamentDiff(detail, form);
    if (Object.keys(patch).length > 0 && (await update.run(id, patch)) === null) return;
    setForm(null);
    tournament.reload();
  }

  async function handleDelete() {
    if ((await remove.run(id)) === null) return;
    router.replace(TOURNAMENTS_HREF);
  }

  return (
    <div className="flex flex-col gap-4">
      <BackLink />
      <PageTitle>{detail.name}</PageTitle>
      <p className="-mt-2 text-sm text-muted" data-testid="tournament-meta">
        {tournamentMeta(detail)}
      </p>

      {form ? (
        <Card as="section" aria-labelledby="edit-tournament-heading" className="flex flex-col gap-3">
          <h2 id="edit-tournament-heading" className="text-lg font-bold">
            {EDIT_TOURNAMENT_LABEL}
          </h2>
          <TournamentFormFields idPrefix="edit-tournament" form={form} errors={errors} disabled={update.busy} onChange={(patch) => setForm({ ...form, ...patch })} />
          {update.error ? <ErrorMessage>{update.error}</ErrorMessage> : null}
          <div className="flex gap-2">
            <Button variant="secondary" disabled={update.busy} onClick={() => setForm(null)}>
              Cancel
            </Button>
            <Button className="flex-1" loading={update.busy} onClick={() => void save()}>
              {SAVE_TOURNAMENT_LABEL}
            </Button>
          </div>
        </Card>
      ) : (
        <Button
          variant="secondary"
          onClick={() => {
            update.clearError();
            setErrors({});
            setForm(tournamentToForm(detail));
          }}
        >
          {EDIT_TOURNAMENT_LABEL}
        </Button>
      )}

      <BriefCard brief={detail.brief} surface={detail.surface} />

      <Card as="section" aria-labelledby="tournament-matches-heading" className="flex flex-col gap-2">
        <h2 id="tournament-matches-heading" className="text-lg font-bold">
          {TOURNAMENT_MATCHES_HEADING}
        </h2>
        {detail.matches.length === 0 ? (
          <p className="text-sm text-muted">{TOURNAMENT_NO_MATCHES}</p>
        ) : (
          <ol className="flex flex-col" aria-label={TOURNAMENT_MATCHES_HEADING}>
            {detail.matches.map((match) => {
              const sessionSurface = detail.sessions.find((session) => session.id === match.session_id)?.surface ?? null;
              return (
                <li key={match.id} className="border-t border-border first:border-t-0">
                  <Link href={`/sessions/${encodeURIComponent(match.session_id)}`} className="flex min-h-11 flex-col gap-0.5 py-2" data-testid="tournament-match">
                    <span className="text-xs text-muted">{dayShort(match.session_date)}</span>
                    <span className="text-sm font-medium">{summarizeMatch(match, sessionSurface)}</span>
                  </Link>
                </li>
              );
            })}
          </ol>
        )}
      </Card>

      <Card as="section" aria-labelledby="tournament-sessions-heading" className="flex flex-col gap-2">
        <h2 id="tournament-sessions-heading" className="text-lg font-bold">
          {TOURNAMENT_SESSIONS_HEADING}
        </h2>
        {detail.sessions.length === 0 ? (
          <p className="text-sm text-muted">{TOURNAMENT_NO_SESSIONS}</p>
        ) : (
          <ol className="flex flex-col" aria-label={TOURNAMENT_SESSIONS_HEADING}>
            {detail.sessions.map((session) => {
              const parts = [
                labelFor(SPORT_LABELS, session.sport),
                formatDuration(session.duration_min),
                session.surface ? SURFACE_LABELS[session.surface] : null,
                session.match_count > 0 ? formatMatchCount(session.match_count) : null,
              ].filter(Boolean);
              return (
                <li key={session.id} className="border-t border-border first:border-t-0">
                  <Link href={`/sessions/${encodeURIComponent(session.id)}`} className="flex min-h-11 flex-col gap-0.5 py-2" data-testid="tournament-session">
                    <span className="text-sm font-semibold">{dayShort(session.session_date)}</span>
                    <span className="text-sm text-muted">{parts.join(" · ")}</span>
                  </Link>
                </li>
              );
            })}
          </ol>
        )}
      </Card>

      <section aria-labelledby="delete-tournament-heading" className="flex flex-col gap-2">
        <h2 id="delete-tournament-heading" className="sr-only">
          {DELETE_TOURNAMENT_LABEL}
        </h2>
        {confirmingDelete ? (
          <Card>
            <p className="text-sm">{TOURNAMENT_DELETE_CONFIRM}</p>
            {remove.error ? <ErrorMessage className="mt-3">{remove.error}</ErrorMessage> : null}
            <div className="mt-3 flex gap-2">
              <Button variant="secondary" disabled={remove.busy} onClick={() => setConfirmingDelete(false)}>
                Keep it
              </Button>
              <Button variant="secondary" className="text-error" loading={remove.busy} onClick={() => void handleDelete()}>
                Yes, delete
              </Button>
            </div>
          </Card>
        ) : (
          <Button variant="secondary" fullWidth onClick={() => setConfirmingDelete(true)}>
            {DELETE_TOURNAMENT_LABEL}
          </Button>
        )}
      </section>
    </div>
  );
}
