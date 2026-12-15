"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useAthleteCapabilities } from "@/components/layout/AthleteProvider";
import { SessionListItem } from "@/components/session/SessionListItem";
import { TournamentsSection } from "@/components/tennis/TournamentsSection";
import { Button, EmptyState, ErrorMessage, SegmentedControl, Spinner, type SegmentOption } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { DEFAULT_PAGE_SIZE, listSessions } from "@/lib/api/endpoints";
import type { SessionSummary } from "@/lib/api/types";
import { parseIsoDate } from "@/lib/format";
import { addDays, formatWeekRange, mondayOf } from "@/lib/load/week";
import { THIS_WEEK_LABEL } from "@/lib/load/weekLabel";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: SessionSummary[]; total: number; moreError: string | null };

export type HistoryTab = "sessions" | "tournaments";

export const HISTORY_TABS: ReadonlyArray<SegmentOption<HistoryTab>> = [
  { value: "sessions", label: "Sessions" },
  { value: "tournaments", label: "Tournaments" },
];

const HISTORY_PANEL_ID = "history-panel";

/** `?tab=tournaments` opens the Tournaments tab (the tournament screen links back to it). */
export function historyTabFromSearch(search: string): HistoryTab {
  return new URLSearchParams(search).get("tab") === "tournaments" ? "tournaments" : "sessions";
}

/**
 * History: the saved sessions, reverse-chronological, 20 at a time, and (Phase 4) a
 * Tournaments tab with the athlete's tournaments and "Add a tournament". Phase 7: the tab only
 * exists with the `tournaments` capability; without it the sessions list stands alone (a
 * `?tab=tournaments` link then shows sessions).
 */
export function HistoryScreen() {
  const router = useRouter();
  const { tournaments } = useAthleteCapabilities();
  const [tab, setTab] = useState<HistoryTab>("sessions");

  // Read on the client only, so the server render and the first client render agree.
  useEffect(() => {
    const fromUrl = historyTabFromSearch(window.location.search);
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (fromUrl !== "sessions") setTab(fromUrl);
  }, []);

  const shown: HistoryTab = tournaments ? tab : "sessions";

  return (
    <div className="flex flex-col gap-3.5 lg:gap-5">
      <h1 className="text-2xl font-bold tracking-tight">History</h1>
      {tournaments ? (
        <SegmentedControl options={HISTORY_TABS} value={shown} onChange={setTab} label="History" panelId={HISTORY_PANEL_ID} />
      ) : null}
      <div id={HISTORY_PANEL_ID} role={tournaments ? "tabpanel" : undefined} aria-label={shown === "sessions" ? "Sessions" : "Tournaments"}>
        {shown === "sessions" ? (
          <SessionsList />
        ) : (
          <TournamentsSection onCreated={(id) => router.push(`/tournaments/${encodeURIComponent(id)}`)} />
        )}
      </div>
    </div>
  );
}

export const LAST_WEEK_LABEL = "Last week";

export type SessionWeekGroup = { start: string; label: string; items: SessionSummary[] };

/**
 * The sessions as the handoff lists them (app-history): under "This week", "Last week", or the
 * week's own date range for anything else. The order of the sessions is kept (newest first);
 * a group is every run of sessions that share a Monday. Presentation only, from `session_date`.
 */
export function groupSessionsByWeek(items: readonly SessionSummary[], now: Date = new Date()): SessionWeekGroup[] {
  const thisWeek = mondayOf(now);
  const lastWeek = addDays(thisWeek, -7);
  const groups: SessionWeekGroup[] = [];
  for (const session of items) {
    const date = parseIsoDate(session.session_date);
    const start = date ? mondayOf(date) : session.session_date;
    const current = groups[groups.length - 1];
    if (current && current.start === start) {
      current.items.push(session);
      continue;
    }
    const label = start === thisWeek ? THIS_WEEK_LABEL : start === lastWeek ? LAST_WEEK_LABEL : date ? formatWeekRange(start) : session.session_date;
    groups.push({ start, label, items: [session] });
  }
  return groups;
}

/** Reverse-chronological list of saved sessions, 20 at a time, grouped by week. */
function SessionsList() {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [state, setState] = useState<State>({ status: "loading" });
  const [fetchingMore, setFetchingMore] = useState(false);

  const loadFirstPage = useCallback(
    () =>
      listSessions(DEFAULT_PAGE_SIZE, 0)
        .then((page) => {
          setState({ status: "ready", items: page.items, total: page.total, moreError: null });
        })
        .catch((error: unknown) => {
          if (redirectIfUnauthorized(error)) return;
          setState({
            status: "error",
            message: isApiError(error) ? error.message : "Couldn't fetch your sessions.",
          });
        }),
    [redirectIfUnauthorized],
  );

  useEffect(() => {
    void loadFirstPage();
  }, [loadFirstPage]);

  function retry() {
    setState({ status: "loading" });
    void loadFirstPage();
  }

  async function loadMore() {
    if (state.status !== "ready") return;
    setFetchingMore(true);
    try {
      const page = await listSessions(DEFAULT_PAGE_SIZE, state.items.length);
      setState((current) =>
        current.status === "ready"
          ? { ...current, items: [...current.items, ...page.items], total: page.total, moreError: null }
          : current,
      );
    } catch (error) {
      if (redirectIfUnauthorized(error)) return;
      const message = isApiError(error) ? error.message : "Couldn't fetch more sessions.";
      setState((current) => (current.status === "ready" ? { ...current, moreError: message } : current));
    } finally {
      setFetchingMore(false);
    }
  }

  return (
    <>
      {state.status === "loading" ? (
        <div className="flex justify-center py-10">
          <Spinner label="Fetching sessions" />
        </div>
      ) : null}

      {state.status === "error" ? (
        <div className="flex flex-col gap-3">
          <ErrorMessage>{state.message}</ErrorMessage>
          <Button variant="secondary" onClick={retry}>
            Try again
          </Button>
        </div>
      ) : null}

      {state.status === "ready" ? (
        state.items.length === 0 ? (
          <EmptyState
            title="No sessions yet"
            description="Log a session on Today and it appears here."
            action={
              <Link
                href="/today"
                className="inline-flex min-h-11 items-center rounded-lg bg-primary px-4 font-semibold text-primary-foreground"
              >
                Log a session
              </Link>
            }
          />
        ) : (
          <div className="flex flex-col gap-3">
            {groupSessionsByWeek(state.items).map((group, index) => (
              <div key={`${group.start}-${String(index)}`} role="group" aria-label={group.label} className="flex flex-col gap-1 lg:gap-2" data-testid="history-week">
                <p aria-hidden="true" className="mt-1 font-mono lg:mt-4 text-[11px] leading-[14px] tracking-[.08em] text-muted uppercase">
                  {group.label}
                </p>
                <ul className="flex flex-col">
                  {group.items.map((session) => (
                    <SessionListItem key={session.id} session={session} />
                  ))}
                </ul>
              </div>
            ))}
            <p className="text-center text-[13px] leading-[18px] text-muted">
              Showing {String(state.items.length)} of {String(state.total)}
            </p>
            {state.moreError ? <ErrorMessage>{state.moreError}</ErrorMessage> : null}
            {state.items.length < state.total ? (
              <Button variant="secondary" fullWidth loading={fetchingMore} onClick={() => void loadMore()}>
                Show more
              </Button>
            ) : null}
          </div>
        )
      ) : null}
    </>
  );
}
