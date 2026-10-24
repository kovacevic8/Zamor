"use client";

import { useId, useMemo, useState } from "react";
import { useAthleteCapabilities, useOptionalAthlete } from "@/components/layout/AthleteProvider";
import { Button, ErrorMessage, Input, Spinner } from "@/components/ui";
import { ACTIVITY_KIND_LABELS, SPORT_LABELS, labelFor } from "@/lib/labels";
import { useKbActivities } from "@/lib/load/hooks";
import type { KBActivityOut, Sport } from "@/lib/api/types";
import { athleteSports } from "@/lib/sport/examples";
import { REMEMBER_HINT } from "@/components/session/RememberPhraseToggle";
import { Sheet } from "./Sheet";

type ActivityPickerProps = {
  open: boolean;
  /** What the athlete wrote, shown in the title so they know what they are matching. */
  nameRaw: string;
  /**
   * The knowledge-base activity the athlete chose (id and display name), and whether to remember
   * `nameRaw` as that activity (always false without `offerRemember`).
   */
  onPick: (choice: KBActivityOut, remember: boolean) => void;
  onClose: () => void;
  /** Shows "Remember this" (AC3.1c, on by default) above the list, for the Body unmapped list. */
  offerRemember?: boolean;
};

/**
 * Listed first when the athlete's profile is not available (tennis is the first supported sport;
 * with a profile the athlete's own sports lead, main sport first, Phase 7).
 */
export const DEFAULT_PREFERRED_SPORT: Sport = "tennis";

/** The search box hint: "serve" only for athletes with serve counts (Phase 7). */
export const SEARCH_PLACEHOLDER_SERVES = "e.g. footwork, serve, squat";
export const SEARCH_PLACEHOLDER_GENERIC = "e.g. footwork, sprints, squat";

export const PICKER_TITLE = "Help us understand this drill";

/** The picker's "Remember this" label: the activity is not chosen yet, so it names the phrase only. */
export function pickerRememberLabel(phrase: string): string {
  return `Remember “${phrase}” as the activity I pick`;
}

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

/** The athlete's sports first (in their order), then everything else in the list's own order. */
export function orderBySport(items: KBActivityOut[], preferredSports: readonly string[]): KBActivityOut[] {
  if (preferredSports.length === 0) return items;
  const rank = (sport: string) => {
    const index = preferredSports.indexOf(sport);
    return index === -1 ? preferredSports.length : index;
  };
  return [...items].sort((a, b) => rank(a.sport) - rank(b.sport));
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
 * sports (from `AthleteProvider`, main sport first) are listed first.
 */
export function ActivityPicker({ open, nameRaw, onPick, onClose, offerRemember = false }: ActivityPickerProps) {
  const [query, setQuery] = useState("");
  const [remember, setRemember] = useState(true);
  const rememberId = useId();
  const phrase = nameRaw.trim();
  const canRemember = offerRemember && phrase.length > 0;
  const athlete = useOptionalAthlete();
  const preferredSports = useMemo(() => (athlete ? athleteSports(athlete) : [DEFAULT_PREFERRED_SPORT]), [athlete]);
  const searchPlaceholder = useAthleteCapabilities().serve_counts ? SEARCH_PLACEHOLDER_SERVES : SEARCH_PLACEHOLDER_GENERIC;
  const { data, loading, error, reload } = useKbActivities();
  const items = useMemo(
    () => orderBySport(filterActivities(data?.items ?? [], query), preferredSports),
    [data, query, preferredSports],
  );

  return (
    <Sheet open={open} title={PICKER_TITLE} onClose={onClose}>
      <div className="flex flex-col gap-3">
        <p className="text-sm text-muted">
          Which activity is <span className="font-semibold text-foreground">&ldquo;{nameRaw}&rdquo;</span>{" "}
          closest to? Your choice updates the estimates for that session.
        </p>
        {canRemember ? (
          <div className="flex flex-col gap-0.5 rounded-chip bg-primary-soft px-3 py-2 text-sm" data-testid="picker-remember">
            <label htmlFor={rememberId} className="flex min-h-11 cursor-pointer items-center gap-3">
              <input
                id={rememberId}
                type="checkbox"
                checked={remember}
                aria-describedby={`${rememberId}-hint`}
                onChange={(event) => setRemember(event.target.checked)}
                className="h-5 w-5 shrink-0 accent-primary"
              />
              <span className="font-medium">{pickerRememberLabel(phrase)}</span>
            </label>
            <p id={`${rememberId}-hint`} className="pl-8 text-xs text-muted">
              {REMEMBER_HINT}
            </p>
          </div>
        ) : null}
        <Input
          id="activity-picker-search"
          label="Search activities"
          type="search"
          autoComplete="off"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder={searchPlaceholder}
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
                    onClick={() => onPick(item, canRemember && remember)}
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
