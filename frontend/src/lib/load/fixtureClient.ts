/**
 * A `LoadClient` that resolves the fixtures in `fixtures.ts`, for unit tests only (the screens
 * use `apiLoadClient` from `client.ts`). It re-dates the fixture week to the requested `start`
 * so week navigation works end to end; the week starting 2026-09-28 is empty and 2026-09-21 is
 * stale, which gives the screens every state they must render. The picker's choices are
 * remembered in memory so a mapped activity disappears from the unmapped list on reload.
 */
import type { WeeklySummary } from "@/lib/api/types";
import type { LoadClient } from "./client";
import {
  EMPTY_WEEKLY_LOAD_FIXTURE,
  KB_ACTIVITIES_FIXTURE,
  RECOMPUTE_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  STALE_WEEKLY_LOAD_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
} from "./fixtures";
import { addDays, weekEnd } from "./week";

export const FIXTURE_EMPTY_WEEK_START = "2026-09-28";
export const FIXTURE_STALE_WEEK_START = "2026-09-21";

/** Moves every date in the fixture week so `start` is its first day. */
export function redateWeek(week: WeeklySummary, start: string): WeeklySummary {
  const offsetOf = (date: string) => week.days.findIndex((day) => day.date === date);
  const moved = (date: string) => {
    const offset = offsetOf(date);
    return offset >= 0 ? addDays(start, offset) : date;
  };
  return {
    ...week,
    start,
    end: weekEnd(start),
    days: week.days.map((day, index) => ({ ...day, date: addDays(start, index) })),
    sessions: week.sessions.map((item) => ({ ...item, session_date: moved(item.session_date) })),
    unmapped: week.unmapped.map((item) => ({ ...item, session_date: moved(item.session_date) })),
  };
}

/** Activities mapped through the picker in this process (fixture state only). */
const mappedActivities = new Set<string>();

function mappedKey(sessionId: string, activityPosition: number): string {
  return `${sessionId}:${String(activityPosition)}`;
}

/** Forgets picker choices made against the fixtures (tests call this between cases). */
export function resetFixtureState(): void {
  mappedActivities.clear();
}

function withoutMapped(week: WeeklySummary): WeeklySummary {
  if (mappedActivities.size === 0) return week;
  const unmapped = week.unmapped.filter(
    (item) => !mappedActivities.has(mappedKey(item.session_id, item.activity_position)),
  );
  const removedBySession = new Map<string, number>();
  for (const item of week.unmapped) {
    if (unmapped.includes(item)) continue;
    removedBySession.set(item.session_id, (removedBySession.get(item.session_id) ?? 0) + 1);
  }
  return {
    ...week,
    unmapped,
    sessions: week.sessions.map((item) => ({
      ...item,
      unmapped: Math.max(0, item.unmapped - (removedBySession.get(item.session_id) ?? 0)),
    })),
  };
}

function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => {
    setTimeout(() => resolve(value), 0);
  });
}

export const fixtureLoadClient: LoadClient = {
  getWeeklyLoad(start) {
    if (start === FIXTURE_EMPTY_WEEK_START) return settle(redateWeek(EMPTY_WEEKLY_LOAD_FIXTURE, start));
    if (start === FIXTURE_STALE_WEEK_START) {
      return settle(withoutMapped(redateWeek(STALE_WEEKLY_LOAD_FIXTURE, start)));
    }
    return settle(withoutMapped(redateWeek(WEEKLY_LOAD_FIXTURE, start)));
  },
  getSessionLoad(sessionId) {
    return settle({
      ...SESSION_LOAD_EXPLANATION_FIXTURE,
      estimate: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate, session_id: sessionId },
    });
  },
  listKbActivities() {
    return settle(KB_ACTIVITIES_FIXTURE);
  },
  recompute() {
    return settle(RECOMPUTE_FIXTURE);
  },
  mapActivity(sessionId, activityPosition) {
    mappedActivities.add(mappedKey(sessionId, activityPosition));
    return settle(undefined);
  },
};
