"use client";

import { useMemo, useState } from "react";
import { useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, Input, Spinner } from "@/components/ui";
import { ACTIVITY_KIND_LABELS, SPORT_LABELS, labelFor } from "@/lib/labels";
import { useKbActivities } from "@/lib/load/hooks";
import type { KBActivityOut, Sport } from "@/lib/api/types";
import { Sheet } from "./Sheet";

type ActivityPickerProps = {
  open: boolean;
  /** What the athlete wrote, shown in the title so they know what they are matching. */
  nameRaw: string;
  /** The knowledge-base activity the athlete chose (id and display name). */
  onPick: (choice: KBActivityOut) => void;
  onClose: () => void;
};

/** Listed first when the athlete's profile is not available (tennis is the first supported sport). */
export const DEFAULT_PREFERRED_SPORT: Sport = "tennis";

export const PICKER_TITLE = "Help us understand this drill";

/** Case-insensitive match on name, id and sport; empty query keeps everything. */
export function filterActivities(items: KBActivityOut[], query: string): KBActivityOut[] {
  const needle = query.trim().toLowerCase();
  if (needle.length === 0) return items;
  return items.filter((item) =>
    [item.name, item.id.replace(/_/g, " "), item.sport, item.kind].some((field) =>
      field.toLowerCase().includes(needle),
    ),
  );
}

function orderBySport(items: KBActivityOut[], preferredSport: string | undefined): KBActivityOut[] {
  if (!preferredSport) return items;
  return [...items].sort((a, b) => {
    const aPreferred = a.sport === preferredSport ? 0 : 1;
    const bPreferred = b.sport === preferredSport ? 0 : 1;
    return aPreferred - bPreferred;
  });
}

/** "Tennis · Drill · by minutes"; sport and kind are shown once when they share a label. */
export function describeActivity(item: KBActivityOut): string {
  const sport = labelFor(SPORT_LABELS, item.sport);
  const kind = labelFor(ACTIVITY_KIND_LABELS, item.kind);
  const parts = sport === kind ? [sport] : [sport, kind];
  return [...parts, `by ${item.base_unit}`].join(" · ");
}

/**
 * Searchable list of knowledge-base activities for an unmatched drill (AC2.6). The athlete's
 * primary sport (from `AthleteProvider`) is listed first.
 */
export function ActivityPicker({ open, nameRaw, onPick, onClose }: ActivityPickerProps) {
  const [query, setQuery] = useState("");
  const preferredSport = useOptionalAthlete()?.primary_sport ?? DEFAULT_PREFERRED_SPORT;
  const { data, loading, error, reload } = useKbActivities();
  const items = useMemo(
    () => orderBySport(filterActivities(data?.items ?? [], query), preferredSport),
    [data, query, preferredSport],
  );

  return (
    <Sheet open={open} title={PICKER_TITLE} onClose={onClose}>
      <div className="flex flex-col gap-3">
        <p className="text-sm text-muted">
          Which activity is <span className="font-semibold text-foreground">&ldquo;{nameRaw}&rdquo;</span>{" "}
          closest to? Your choice updates the estimates for that session.
        </p>
        <Input
          id="activity-picker-search"
          label="Search activities"
          type="search"
          autoComplete="off"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="e.g. footwork, serve, squat"
        />
        {loading ? (
          <div className="flex justify-center py-6">
            <Spinner label="Fetching activities" />
          </div>
        ) : null}
        {error ? (
          <div className="flex flex-col gap-2">
            <ErrorMessage>{error}</ErrorMessage>
            <Button variant="secondary" onClick={reload}>
              Try again
            </Button>
          </div>
        ) : null}
        {data ? (
          items.length === 0 ? (
            <p className="text-sm text-muted">No activities match &ldquo;{query}&rdquo;.</p>
          ) : (
            <ul className="flex flex-col gap-1" aria-label="Activities">
              {items.map((item) => (
                <li key={item.id}>
                  <button
                    type="button"
                    onClick={() => onPick(item)}
                    className="flex min-h-11 w-full flex-col items-start rounded-lg border border-border bg-surface px-3 py-2 text-left hover:bg-surface-muted"
                  >
                    <span className="text-sm font-medium">{item.name}</span>
                    <span className="text-xs text-muted">{describeActivity(item)}</span>
                  </button>
                </li>
              ))}
            </ul>
          )
        ) : null}
        {data ? (
          <p className="text-xs text-muted">Knowledge base version {data.kb_version}</p>
        ) : null}
      </div>
    </Sheet>
  );
}
