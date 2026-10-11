"use client";

import Link from "next/link";
import { useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { Button, Card, ErrorMessage, Spinner } from "@/components/ui";
import { createTournament } from "@/lib/api/endpoints";
import type { TournamentOut } from "@/lib/api/types";
import { SURFACE_LABELS } from "@/lib/labels";
import { useMutation } from "@/lib/phase3/hooks";
import { hasErrors } from "@/lib/session/activityForm";
import { formatDateRange } from "@/lib/tennis/brief";
import {
  ADD_TOURNAMENT_LABEL,
  NO_TOURNAMENTS_MESSAGE,
  SAVE_TOURNAMENT_LABEL,
  TOURNAMENTS_HEADING,
  TOURNAMENT_SAVE_ERROR,
} from "@/lib/tennis/copy";
import { useTournaments } from "@/lib/tennis/hooks";
import {
  emptyTournamentForm,
  formToTournamentIn,
  validateTournamentForm,
  type TournamentForm,
  type TournamentFormErrors,
} from "@/lib/tennis/tournamentForm";
import { TournamentFormFields } from "./TournamentFormFields";

/** One tournament row: the whole card links to `/tournaments/{id}`. */
function TournamentRow({ tournament }: { tournament: TournamentOut }) {
  const range = formatDateRange(tournament.start_date, tournament.end_date);
  const surface = tournament.surface ? SURFACE_LABELS[tournament.surface] : null;
  const meta = [range, surface, tournament.location].filter(Boolean).join(" · ");
  return (
    <Card as="li" className="p-0">
      <Link href={`/tournaments/${encodeURIComponent(tournament.id)}`} className="flex min-h-11 flex-col gap-1 rounded-card px-4 py-3">
        <span className="font-semibold">{tournament.name}</span>
        <span className="text-sm text-muted">{meta}</span>
      </Link>
    </Card>
  );
}

/**
 * The Tournaments tab of History: the athlete's tournaments, newest first, each linking to its
 * screen, and "Add a tournament" (`POST /tournaments`) which opens the new tournament.
 */
export function TournamentsSection({ onCreated }: { onCreated: (id: string) => void }) {
  const tournaments = useTournaments();
  const create = useMutation(createTournament, TOURNAMENT_SAVE_ERROR);
  const [form, setForm] = useState<TournamentForm | null>(null);
  const [errors, setErrors] = useState<TournamentFormErrors>({});

  async function save() {
    if (!form) return;
    const next = validateTournamentForm(form);
    setErrors(next);
    if (hasErrors(next)) return;
    const created = await create.run(formToTournamentIn(form));
    if (!created) return;
    setForm(null);
    onCreated(created.id);
  }

  return (
    <section aria-labelledby="tournaments-heading" className="flex flex-col gap-3">
      <h2 id="tournaments-heading" className="sr-only">
        {TOURNAMENTS_HEADING}
      </h2>
      {form ? (
        <Card className="flex flex-col gap-3">
          <h3 className="text-lg font-bold">{ADD_TOURNAMENT_LABEL}</h3>
          <TournamentFormFields idPrefix="new-tournament" form={form} errors={errors} disabled={create.busy} onChange={(patch) => setForm({ ...form, ...patch })} />
          {create.error ? <ErrorMessage>{create.error}</ErrorMessage> : null}
          <div className="flex gap-2">
            <Button variant="secondary" disabled={create.busy} onClick={() => setForm(null)}>
              Cancel
            </Button>
            <Button className="flex-1" loading={create.busy} onClick={() => void save()}>
              {SAVE_TOURNAMENT_LABEL}
            </Button>
          </div>
        </Card>
      ) : (
        <Button
          variant="secondary"
          fullWidth
          onClick={() => {
            create.clearError();
            setErrors({});
            setForm(emptyTournamentForm(todayIso()));
          }}
        >
          {ADD_TOURNAMENT_LABEL}
        </Button>
      )}

      {tournaments.loading ? (
        <div className="flex justify-center py-6">
          <Spinner label="Fetching tournaments" />
        </div>
      ) : null}
      {tournaments.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{tournaments.error}</ErrorMessage>
          <Button variant="secondary" onClick={tournaments.reload}>
            Try again
          </Button>
        </div>
      ) : null}
      {tournaments.data ? (
        tournaments.data.items.length === 0 ? (
          <p className="text-sm text-muted">{NO_TOURNAMENTS_MESSAGE}</p>
        ) : (
          <ul className="flex flex-col gap-2" aria-label={TOURNAMENTS_HEADING}>
            {tournaments.data.items.map((tournament) => (
              <TournamentRow key={tournament.id} tournament={tournament} />
            ))}
          </ul>
        )
      ) : null}
    </section>
  );
}
