"use client";

import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";
import { todayIso } from "@/components/auth/validation";
import { RecordEditor, type RecordScope } from "@/components/records/RecordEditor";
import { RecordRows } from "@/components/records/RecordRows";
import { Button, EmptyState, ErrorMessage, PageTitle, Spinner, Tabs } from "@/components/ui";
import type { RecordType, SharedAthleteOut } from "@/lib/api/types";
import { cn } from "@/lib/cn";
import { formatDate } from "@/lib/format";
import { toIsoDate } from "@/lib/load/week";
import {
  ACCESS_INTRO,
  ACCESS_PERSONAL,
  HEALTH_INTRO,
  HEALTH_RECORDS_HEADING,
  NEW_RECORD_LABEL,
  TABS_LABEL,
  TAB_ACCESS,
  TAB_HEALTH,
  TAB_OVERVIEW,
  TAB_TIMELINE,
  NOTHING_SHARED_YET,
  TIMELINE_HEADING,
  accessTeamLine,
  accessUntilLine,
} from "@/lib/records/copy";
import { writableTypes } from "@/lib/records/forms";
import { useRecordCapabilities, useRecords } from "@/lib/records/hooks";
import {
  BACK_TO_SHARED,
  SHARED_NOT_FOUND_DESCRIPTION,
  SHARED_NOT_FOUND_TITLE,
  SHARED_READ_ONLY_NOTE,
  SHARED_VIEW_LABEL,
  categoryLabel,
  roleLabel,
  sharedBanner,
  type SharableCategory,
} from "@/lib/sharing/copy";
import { orderedCategories } from "@/lib/sharing/grantForm";
import { useSharedAthletes } from "@/lib/sharing/hooks";
import { useTeams } from "@/lib/teams/hooks";
import { useHydrated } from "@/lib/useHydrated";
import { SharedLoadView, SharedMatchesView, SharedSessionsView, SharedSorenessView, SharedWellnessView } from "./SharedViews";

const VIEWS: Record<SharableCategory, typeof SharedLoadView> = {
  training: SharedSessionsView,
  load: SharedLoadView,
  wellness: SharedWellnessView,
  soreness: SharedSorenessView,
  matches: SharedMatchesView,
};

const OVERVIEW_CATEGORIES: readonly SharableCategory[] = ["training", "load", "matches"];
const HEALTH_CATEGORIES: readonly SharableCategory[] = ["wellness", "soreness"];
const HEALTH_RECORD_TYPES: ReadonlySet<RecordType> = new Set<RecordType>(["clinical_note", "restriction_summary", "nutrition_note"]);

type Tab = "overview" | "timeline" | "health" | "access";
const TAB_LABELS: Record<Tab, string> = { overview: TAB_OVERVIEW, timeline: TAB_TIMELINE, health: TAB_HEALTH, access: TAB_ACCESS };
const PANEL_ID = "athlete-tab-panel";

function BackLink() {
  return (
    <Link href="/shared" className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline">
      <span aria-hidden="true">‹&nbsp;</span>
      {BACK_TO_SHARED}
    </Link>
  );
}

/** One category at a time (only the open one is fetched, so "who viewed what" lists what was looked at). */
function CategoryViews({
  categories,
  athleteId,
  today,
  onNotShared,
}: {
  categories: readonly SharableCategory[];
  athleteId: string;
  today: string | null;
  onNotShared: () => void;
}) {
  const [chosen, setChosen] = useState<SharableCategory | null>(null);
  const current = chosen && categories.includes(chosen) ? chosen : (categories[0] ?? null);
  if (current === null) return null;
  const View = VIEWS[current];
  return (
    <div className="flex flex-col gap-3">
      {categories.length > 1 ? (
        <div role="group" aria-label={SHARED_VIEW_LABEL} className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1">
          {categories.map((category) => (
            <button
              key={category}
              type="button"
              aria-pressed={category === current}
              onClick={() => setChosen(category)}
              className={cn(
                "inline-flex min-h-11 shrink-0 items-center rounded-chip border px-4 text-sm",
                category === current ? "border-primary bg-primary-soft font-semibold" : "border-border bg-surface hover:bg-surface-muted",
              )}
            >
              {categoryLabel(category)}
            </button>
          ))}
        </div>
      ) : null}
      <section aria-labelledby="shared-view-heading" className="flex flex-col gap-3">
        <h2 id="shared-view-heading" className="text-lg font-bold">
          {categoryLabel(current)}
        </h2>
        <View key={current} athleteId={athleteId} today={today} onNotShared={onNotShared} />
      </section>
    </div>
  );
}

function AccessList({ grants, teamName, hydrated }: { grants: readonly SharedAthleteOut[]; teamName: (id: string) => string; hydrated: boolean }) {
  return (
    <section aria-labelledby="access-heading" className="flex flex-col gap-2">
      <h2 id="access-heading" className="text-lg font-bold">
        {TAB_ACCESS}
      </h2>
      <p className="text-sm text-muted">{ACCESS_INTRO}</p>
      <ul className="flex flex-col gap-2" aria-label={TAB_ACCESS}>
        {grants.map((grant) => (
          <li key={grant.grant_id} className="flex flex-col gap-1 rounded-card bg-surface p-4 shadow-card" data-testid="access-grant">
            <span className="font-semibold">{grant.team_id ? accessTeamLine(teamName(grant.team_id)) : ACCESS_PERSONAL}</span>
            <span className="text-sm">
              {roleLabel(grant.role)} · {grant.categories.map((category) => categoryLabel(category)).join(", ")}
            </span>
            {hydrated ? <span className="text-xs text-muted">{accessUntilLine(formatDate(toIsoDate(new Date(grant.ends_at))))}</span> : null}
          </li>
        ))}
      </ul>
    </section>
  );
}

/**
 * One athlete's page for the people they share with (`/shared/[athleteId]`, Phase 7b tabs):
 * Overview (training, load, matches), Timeline (records the viewer may read, and the editor for
 * the kinds this viewer may write), Health & Recovery (wellness, soreness and health notes) and
 * Team & Access (what is shared, through which team, until when). A tab appears only when it
 * has something the viewer may see; tabs never carry counts, so a hidden section leaks nothing.
 * The Timeline tab is always there: the record list answers an empty list when nothing is readable. Read-only data views, no
 * messaging; the banner says the views are recorded.
 */
export function SharedAthleteScreen({ athleteId }: { athleteId: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const hydrated = useHydrated();
  const today = hydrated ? todayIso() : null;
  const athletes = useSharedAthletes();
  const capabilities = useRecordCapabilities();
  const teams = useTeams();
  const [notShared, setNotShared] = useState(false);
  const [writing, setWriting] = useState(false);
  const [chosenTab, setChosenTab] = useState<Tab | null>(null);
  const handleNotShared = useCallback(() => setNotShared(true), []);

  const grants = (athletes.data?.items ?? []).filter((item) => item.athlete_id === athleteId);
  const athlete = grants[0] ?? null;
  const records = useRecords(athlete ? { athleteId } : null);
  const clinicalEnabled = capabilities.data?.clinical_notes_enabled ?? false;

  if (athletes.loading) return <Spinner label="Fetching what they share" />;
  if (athletes.error) {
    return (
      <div className="flex flex-col gap-3">
        <BackLink />
        <ErrorMessage>{athletes.error}</ErrorMessage>
        <div>
          <Button variant="secondary" onClick={athletes.reload}>
            Try again
          </Button>
        </div>
      </div>
    );
  }

  const categories = orderedCategories(grants.flatMap((grant) => grant.categories));
  const overview = categories.filter((category) => OVERVIEW_CATEGORIES.includes(category as SharableCategory)) as SharableCategory[];
  const health = categories.filter((category) => HEALTH_CATEGORIES.includes(category as SharableCategory)) as SharableCategory[];
  const recordItems = records.data?.items ?? [];
  const healthRecords = recordItems.filter((record) => HEALTH_RECORD_TYPES.has(record.record_type));

  // Kinds of note this viewer may start, and in which contexts (one scope per grant that allows it).
  const teamName = (id: string) => teams.data?.items.find((team) => team.id === id)?.name ?? "a team";
  const scopesFor = (type: RecordType): RecordScope[] =>
    grants
      .filter((grant) => writableTypes(grant.role, grant.categories, clinicalEnabled).includes(type))
      .map((grant) => ({ teamId: grant.team_id ?? null, label: grant.team_id ? teamName(grant.team_id) : ACCESS_PERSONAL }));
  const writable = [...new Set(grants.flatMap((grant) => writableTypes(grant.role, grant.categories, clinicalEnabled)))];

  const tabs: Tab[] = [];
  if (overview.length > 0) tabs.push("overview");
  if (records.data || writable.length > 0) tabs.push("timeline");
  if (health.length > 0 || healthRecords.length > 0) tabs.push("health");
  if (athlete) tabs.push("access");

  if (!athlete || notShared || tabs.length === 0) {
    return (
      <div className="flex flex-col gap-4" data-testid="shared-not-found">
        <BackLink />
        <PageTitle>{SHARED_NOT_FOUND_TITLE}</PageTitle>
        <EmptyState title={SHARED_NOT_FOUND_TITLE} description={SHARED_NOT_FOUND_DESCRIPTION} />
      </div>
    );
  }

  // The tab lives in the page's state and in `?tab=` (so a record's back link returns to it).
  const requested = (chosenTab ?? searchParams.get("tab")) as Tab | null;
  const tab: Tab = requested && tabs.includes(requested) ? requested : (tabs[0] ?? "access");
  const selectTab = (next: Tab) => {
    setWriting(false);
    setChosenTab(next);
    router.replace(`/shared/${athleteId}?tab=${next}`, { scroll: false });
  };

  return (
    <div className="flex flex-col gap-4">
      <BackLink />
      <PageTitle>{athlete.display_name}</PageTitle>
      <p className="rounded-card bg-primary-soft px-4 py-3 text-sm font-semibold" role="note" data-testid="shared-banner">
        {sharedBanner(athlete.display_name)}
      </p>
      <p className="text-xs text-muted">{SHARED_READ_ONLY_NOTE}</p>
      <Tabs options={tabs.map((value) => ({ value, label: TAB_LABELS[value] }))} value={tab} onChange={selectTab} label={TABS_LABEL} panelId={PANEL_ID} />
      <div id={PANEL_ID} role="tabpanel" aria-label={TAB_LABELS[tab]} className="flex flex-col gap-4">
        {tab === "overview" ? <CategoryViews categories={overview} athleteId={athlete.athlete_id} today={today} onNotShared={handleNotShared} /> : null}
        {tab === "health" ? (
          <>
            <p className="text-sm text-muted">{HEALTH_INTRO}</p>
            <CategoryViews categories={health} athleteId={athlete.athlete_id} today={today} onNotShared={handleNotShared} />
            {healthRecords.length > 0 ? (
              <section aria-labelledby="health-records-heading" className="flex flex-col gap-2">
                <h2 id="health-records-heading" className="text-lg font-bold">
                  {HEALTH_RECORDS_HEADING}
                </h2>
                <RecordRows items={healthRecords} label={HEALTH_RECORDS_HEADING} hydrated={hydrated} />
              </section>
            ) : null}
          </>
        ) : null}
        {tab === "timeline" ? (
          <section aria-labelledby="timeline-heading" className="flex flex-col gap-3">
            <h2 id="timeline-heading" className="text-lg font-bold">
              {TIMELINE_HEADING}
            </h2>
            {writable.length > 0 && !writing ? (
              <div>
                <Button onClick={() => setWriting(true)}>{NEW_RECORD_LABEL}</Button>
              </div>
            ) : null}
            {writing && today ? (
              <RecordEditor
                athleteId={athlete.athlete_id}
                subjectAthleteId={athlete.athlete_id}
                types={writable}
                scopes={scopesFor}
                today={today}
                onCancel={() => setWriting(false)}
                onSaved={(saved) => router.push(`/records/${saved.id}`)}
              />
            ) : null}
            {records.loading ? <Spinner label="Fetching records" /> : null}
            {records.error ? <ErrorMessage>{records.error}</ErrorMessage> : null}
            {!records.loading && !records.error && recordItems.length === 0 ? <p className="text-sm text-muted">{NOTHING_SHARED_YET}</p> : null}
            {recordItems.length > 0 ? <RecordRows items={recordItems} label={TIMELINE_HEADING} hydrated={hydrated} /> : null}
          </section>
        ) : null}
        {tab === "access" ? <AccessList grants={grants} teamName={teamName} hydrated={hydrated} /> : null}
      </div>
    </div>
  );
}

