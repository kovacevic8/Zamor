"use client";

import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { todayIso } from "@/components/auth/validation";
import { useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, Input, PageTitle, Spinner } from "@/components/ui";
import {
  CLEAR_SEARCH,
  MY_RECORD_INTRO,
  MY_RECORD_TITLE,
  NEW_RECORD_LABEL,
  SCOPE_PERSONAL,
  SEARCH_BUTTON,
  SEARCH_LABEL,
  TIMELINE_EMPTY,
  TIMELINE_HEADING,
} from "@/lib/records/copy";
import { OWN_WRITABLE_TYPES } from "@/lib/records/forms";
import { useRecords } from "@/lib/records/hooks";
import { STAFF_NOTES_ADULTS_ONLY } from "@/lib/records/healthCopy";
import { useTeams } from "@/lib/teams/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { HealthProblemsSection } from "./HealthProblemsSection";
import { MeasurementsSection } from "./MeasurementsSection";
import { RecordEditor, type RecordScope } from "./RecordEditor";
import { RecordRows } from "./RecordRows";

/**
 * `/records` (Phase 7b): every record about the athlete they may read (approved records by
 * staff, and their own notes), newest first, with search; the athlete writes their own practice
 * notes here (personal, or in the context of a team they are an athlete in). That part is adults
 * only, like every Phase 7b endpoint.
 *
 * Below it (2026-12-04): the athlete's own private log, "Health problems" and "Measurements".
 * Those two are for every athlete, minors included: nobody else can read them, so a minor sees
 * them with one line saying staff notes are for adults.
 */
export function MyRecordScreen() {
  const router = useRouter();
  const hydrated = useHydrated();
  const athlete = useOptionalAthlete();
  const adult = athlete !== null && !athlete.is_minor;
  const [query, setQuery] = useState("");
  const [search, setSearch] = useState("");
  const [writing, setWriting] = useState(false);
  const records = useRecords(adult ? (search ? { q: search } : {}) : null);
  const teams = useTeams(adult);

  if (athlete === null) return <Spinner label="Fetching your record" />;
  const today = hydrated ? todayIso() : "";
  // The athlete's own private log: for every athlete, minors included (owner-only on the server).
  const ownLog = (
    <>
      <HealthProblemsSection today={today} />
      <MeasurementsSection today={today} />
    </>
  );
  if (!adult) {
    return (
      <div className="flex flex-col gap-4">
        <PageTitle>{MY_RECORD_TITLE}</PageTitle>
        {ownLog}
        <p className="border-t border-border/70 pt-5 text-sm text-muted" data-testid="staff-notes-adults-only">
          {STAFF_NOTES_ADULTS_ONLY}
        </p>
      </div>
    );
  }

  const scopes: RecordScope[] = [
    { teamId: null, label: SCOPE_PERSONAL },
    ...(teams.data?.items ?? [])
      .filter((team) => team.my_role === "athlete" && team.my_status === "active")
      .map((team) => ({ teamId: team.id, label: `${team.name} (${team.organization_name})` })),
  ];
  const items = records.data?.items ?? [];

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSearch(query.trim().slice(0, 100));
  }

  return (
    <div className="flex flex-col gap-4">
      <PageTitle>{MY_RECORD_TITLE}</PageTitle>
      <p className="text-sm text-muted">{MY_RECORD_INTRO}</p>
      {writing ? (
        <RecordEditor
          athleteId={null}
          subjectAthleteId={athlete.id}
          types={OWN_WRITABLE_TYPES}
          scopes={scopes}
          today={today}
          onCancel={() => setWriting(false)}
          onSaved={(saved) => router.push(`/records/${saved.id}`)}
        />
      ) : (
        <div>
          <Button onClick={() => setWriting(true)}>{NEW_RECORD_LABEL}</Button>
        </div>
      )}
      <form role="search" onSubmit={handleSearch} className="flex items-end gap-2">
        <div className="min-w-0 flex-1">
          <Input id="records-search" type="search" label={SEARCH_LABEL} maxLength={100} value={query} onChange={(event) => setQuery(event.target.value)} />
        </div>
        <Button type="submit" variant="secondary">
          {SEARCH_BUTTON}
        </Button>
        {search ? (
          <Button
            variant="ghost"
            onClick={() => {
              setQuery("");
              setSearch("");
            }}
          >
            {CLEAR_SEARCH}
          </Button>
        ) : null}
      </form>
      <section aria-labelledby="my-timeline-heading" className="flex flex-col gap-2">
        <h2 id="my-timeline-heading" className="text-lg font-bold">
          {TIMELINE_HEADING}
        </h2>
        {records.loading ? <Spinner label="Fetching records" /> : null}
        {records.error ? <ErrorMessage>{records.error}</ErrorMessage> : null}
        {!records.loading && items.length === 0 && !records.error ? <p className="text-sm text-muted">{TIMELINE_EMPTY}</p> : null}
        {items.length > 0 ? <RecordRows items={items} label={TIMELINE_HEADING} hydrated={hydrated} /> : null}
      </section>
      {ownLog}
    </div>
  );
}
