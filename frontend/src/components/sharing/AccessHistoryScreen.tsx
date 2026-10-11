"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Button, Card, EmptyState, ErrorMessage, PageTitle, Spinner } from "@/components/ui";
import type { AccessLogItem } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import {
  BACK_TO_SHARING,
  DELETED_VIEWER,
  HISTORY_EMPTY_DESCRIPTION,
  HISTORY_EMPTY_TITLE,
  HISTORY_INTRO,
  HISTORY_TITLE,
  SHOW_MORE_LABEL,
  categoryLabel,
  roleLabel,
  viewedLine,
} from "@/lib/sharing/copy";
import { ACCESS_LOG_PAGE_SIZE, useAccessLog } from "@/lib/sharing/hooks";
import { useHydrated } from "@/lib/useHydrated";

export const ACCESS_LIST_LABEL = "Views of your data, newest first";

/**
 * "Who viewed what" (`/you/sharing/history`, decision 6): every read of the athlete's data
 * through a grant, newest first (viewer, role, category, when). Pages of 50 with "Show more".
 */
export function AccessHistoryScreen() {
  const hydrated = useHydrated();
  const [offset, setOffset] = useState(0);
  const page = useAccessLog(offset);
  const [items, setItems] = useState<AccessLogItem[]>([]);

  useEffect(() => {
    if (!page.data) return;
    const loaded = page.data;
    // eslint-disable-next-line react-hooks/set-state-in-effect -- appends a fetched page to the list
    setItems((current) => (loaded.offset === 0 ? loaded.items : [...current, ...loaded.items.filter((item) => !current.some((c) => c.id === item.id))]));
  }, [page.data]);

  const total = page.data?.total ?? 0;
  const more = items.length < total;

  return (
    <div className="flex flex-col gap-4">
      <Link href="/you/sharing" className="inline-flex min-h-11 items-center self-start text-sm font-semibold text-primary underline-offset-2 hover:underline">
        <span aria-hidden="true">‹&nbsp;</span>
        {BACK_TO_SHARING}
      </Link>
      <PageTitle>{HISTORY_TITLE}</PageTitle>
      <p className="text-sm text-muted">{HISTORY_INTRO}</p>
      {page.error ? (
        <div className="flex flex-col gap-2">
          <ErrorMessage>{page.error}</ErrorMessage>
          <div>
            <Button variant="secondary" onClick={page.reload}>
              Try again
            </Button>
          </div>
        </div>
      ) : null}
      {page.data && items.length === 0 && offset === 0 ? <EmptyState title={HISTORY_EMPTY_TITLE} description={HISTORY_EMPTY_DESCRIPTION} /> : null}
      {items.length > 0 && hydrated ? (
        <ul className="flex flex-col gap-2" aria-label={ACCESS_LIST_LABEL}>
          {items.map((item) => (
            <Card as="li" key={item.id} className="flex flex-col gap-0.5 py-3" data-testid="access-row">
              <span className="font-semibold">{item.viewer_display_name ?? DELETED_VIEWER}</span>
              <span className="text-sm">{viewedLine(roleLabel(item.role), categoryLabel(item.category))}</span>
              <span className="text-sm text-muted">
                <time dateTime={item.viewed_at}>{formatDateTime(item.viewed_at)}</time>
              </span>
            </Card>
          ))}
        </ul>
      ) : null}
      {page.loading ? <Spinner label="Fetching who viewed what" /> : null}
      {more && !page.loading ? (
        <div>
          <Button variant="secondary" onClick={() => setOffset(offset + ACCESS_LOG_PAGE_SIZE)}>
            {SHOW_MORE_LABEL}
          </Button>
        </div>
      ) : null}
    </div>
  );
}
