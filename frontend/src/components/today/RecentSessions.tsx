"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Button, Card, EmptyState, ErrorMessage, Skeleton, SkeletonGroup } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { listSessions } from "@/lib/api/endpoints";
import type { SessionSummary } from "@/lib/api/types";
import { formatActivityCount, formatDate, formatDuration } from "@/lib/format";
import { SPORT_LABELS, labelFor } from "@/lib/labels";
import { formatMatchCount } from "@/lib/tennis/brief";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

export const RECENT_LIMIT = 5;

/** One concise row: date and sport, then duration and counts; the whole row is the link. */
function RecentRow({ session }: { session: SessionSummary }) {
  const sport = labelFor(SPORT_LABELS, session.sport);
  const matches = session.match_count > 0 ? formatMatchCount(session.match_count) : null;
  return (
    <li>
      <Link
        href={`/sessions/${session.id}`}
        className="flex min-h-14 items-center justify-between gap-3 rounded-chip px-4 py-2.5 transition-colors hover:bg-surface-muted"
        aria-label={`${formatDate(session.session_date)}, ${sport}, ${formatDuration(session.duration_min)}, ${formatActivityCount(session.activity_count)}${matches ? `, ${matches}` : ""}`}
      >
        <span className="flex min-w-0 flex-col">
          <span className="truncate text-sm font-semibold">{formatDate(session.session_date)}</span>
          <span className="truncate text-xs text-muted">
            {formatDuration(session.duration_min)} · {formatActivityCount(session.activity_count)}
            {matches ? ` · ${matches}` : ""}
          </span>
        </span>
        <span className="flex shrink-0 items-center gap-2 text-sm text-muted">
          {sport}
          <span aria-hidden="true">›</span>
        </span>
      </Link>
    </li>
  );
}

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: SessionSummary[]; total: number };

/** The last few saved sessions under the composer, with a link to the full History. */
export function RecentSessions() {
  const redirectIfUnauthorized = useUnauthorizedRedirect();
  const [state, setState] = useState<State>({ status: "loading" });

  const load = useCallback(
    () =>
      listSessions(RECENT_LIMIT, 0)
        .then((page) => {
          setState({ status: "ready", items: page.items, total: page.total });
        })
        .catch((error: unknown) => {
          if (redirectIfUnauthorized(error)) return;
          setState({
            status: "error",
            message: isApiError(error) ? error.message : "Couldn't fetch your recent sessions.",
          });
        }),
    [redirectIfUnauthorized],
  );

  useEffect(() => {
    void load();
  }, [load]);

  function retry() {
    setState({ status: "loading" });
    void load();
  }

  return (
    <section aria-labelledby="recent-heading" className="flex flex-col gap-2">
      <div className="flex items-center justify-between">
        <h2 id="recent-heading" className="text-lg leading-snug font-bold tracking-tight">
          Recent sessions
        </h2>
        <Link
          href="/history"
          className="inline-flex min-h-11 items-center text-sm font-semibold text-primary underline-offset-2 hover:underline"
        >
          See all
        </Link>
      </div>
      {state.status === "loading" ? (
        <SkeletonGroup label="Fetching recent sessions" className="gap-0 rounded-card bg-surface p-1.5 shadow-card">
          {[0, 1, 2].map((row) => (
            <span key={row} aria-hidden="true" className="flex min-h-14 flex-col justify-center gap-1.5 px-4">
              <Skeleton className="h-3.5 w-32" />
              <Skeleton className="h-3 w-20" />
            </span>
          ))}
        </SkeletonGroup>
      ) : null}
      {state.status === "error" ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{state.message}</ErrorMessage>
          <Button variant="secondary" onClick={retry}>
            Try again
          </Button>
        </div>
      ) : null}
      {state.status === "ready" ? (
        state.items.length === 0 ? (
          <EmptyState title="No sessions yet" description="Your first one will show up here." />
        ) : (
          <Card className="p-1.5">
            <ul className="flex flex-col divide-y divide-border">
              {state.items.map((session) => (
                <RecentRow key={session.id} session={session} />
              ))}
            </ul>
          </Card>
        )
      ) : null}
    </section>
  );
}
