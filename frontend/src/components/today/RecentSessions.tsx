"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { SessionListItem } from "@/components/session/SessionListItem";
import { Button, ErrorMessage, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { listSessions } from "@/lib/api/endpoints";
import type { SessionSummary } from "@/lib/api/types";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

export const RECENT_LIMIT = 5;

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
    <section aria-labelledby="recent-heading" className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between">
        <h2 id="recent-heading" className="text-lg font-semibold">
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
        <div className="flex justify-center py-4">
          <Spinner label="Fetching recent sessions" />
        </div>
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
          <p className="text-sm text-muted">No sessions yet. Your first one will show up here.</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {state.items.map((session) => (
              <SessionListItem key={session.id} session={session} />
            ))}
          </ul>
        )
      ) : null}
    </section>
  );
}
