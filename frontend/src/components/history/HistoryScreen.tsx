"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { SessionListItem } from "@/components/session/SessionListItem";
import { Button, EmptyState, ErrorMessage, Spinner } from "@/components/ui";
import { isApiError } from "@/lib/api/client";
import { DEFAULT_PAGE_SIZE, listSessions } from "@/lib/api/endpoints";
import type { SessionSummary } from "@/lib/api/types";
import { useUnauthorizedRedirect } from "@/lib/useUnauthorizedRedirect";

type State =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; items: SessionSummary[]; total: number; moreError: string | null };

/** Reverse-chronological list of saved sessions, 20 at a time. */
export function HistoryScreen() {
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
      <h1 className="mb-4 text-2xl font-bold tracking-tight">History</h1>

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
            description="Describe today's training and it will show up here."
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
            <ul className="flex flex-col gap-2">
              {state.items.map((session) => (
                <SessionListItem key={session.id} session={session} />
              ))}
            </ul>
            <p className="text-center text-sm text-muted">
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
