/**
 * Data access for the load screens.
 *
 * TODO(T4b): replace the fixture implementation below with calls to `@/lib/api/endpoints.ts`
 * (`getWeeklyLoad` -> `GET /load/weekly?start=`, `getSessionLoad` -> `GET /load/sessions/{id}`,
 * `listKbActivities` -> `GET /kb/activities`, `recompute` -> `POST /load/recompute`). Keep the
 * `LoadClient` interface unchanged: `hooks.ts` and every component depend only on it.
 *
 * The fixture client re-dates the fixture week to the requested `start` so week navigation
 * works end to end; the week starting 2026-09-28 is empty and 2026-09-21 is stale, which gives
 * the screens every state they must render.
 */
import {
  EMPTY_WEEKLY_LOAD_FIXTURE,
  KB_ACTIVITIES_FIXTURE,
  RECOMPUTE_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  STALE_WEEKLY_LOAD_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
} from "./fixtures";
import type {
  KBActivitiesResponse,
  RecomputeResponse,
  SessionLoadExplanation,
  WeeklyLoadResponse,
} from "./types";
import { addDays, weekEnd } from "./week";

export type LoadClient = {
  getWeeklyLoad(start: string): Promise<WeeklyLoadResponse>;
  getSessionLoad(sessionId: string): Promise<SessionLoadExplanation>;
  listKbActivities(): Promise<KBActivitiesResponse>;
  recompute(): Promise<RecomputeResponse>;
  /**
   * "Help us understand this drill": maps an unmatched activity to a knowledge-base id.
   * TODO(T4b): `patchActivity(sessionId, activityPosition, { canonical_id })` from
   * `@/lib/api/endpoints` (the backend records a correction and recomputes the estimate).
   */
  mapActivity(sessionId: string, activityPosition: number, canonicalId: string): Promise<void>;
};

export const FIXTURE_EMPTY_WEEK_START = "2026-09-28";
export const FIXTURE_STALE_WEEK_START = "2026-09-21";

/** Moves every date in the fixture week so `start` is its first day. */
export function redateWeek(week: WeeklyLoadResponse, start: string): WeeklyLoadResponse {
  return {
    ...week,
    start,
    end: weekEnd(start),
    days: week.days.map((day, index) => ({ ...day, date: addDays(start, index) })),
    unmapped: week.unmapped.map((item) => {
      const offset = week.days.findIndex((day) => day.date === item.session_date);
      return { ...item, session_date: offset >= 0 ? addDays(start, offset) : item.session_date };
    }),
  };
}

/** Activities mapped through the picker in this browser session (fixture state only). */
const mappedActivities = new Set<string>();

function mappedKey(sessionId: string, activityPosition: number): string {
  return `${sessionId}:${String(activityPosition)}`;
}

/** Forgets picker choices made against the fixtures (tests call this between cases). */
export function resetFixtureState(): void {
  mappedActivities.clear();
}

function withoutMapped(week: WeeklyLoadResponse): WeeklyLoadResponse {
  if (mappedActivities.size === 0) return week;
  return {
    ...week,
    unmapped: week.unmapped.filter(
      (item) => !mappedActivities.has(mappedKey(item.session_id, item.activity_position)),
    ),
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

/** The client the hooks use. TODO(T4b): point this at the API-backed implementation. */
export const loadClient: LoadClient = fixtureLoadClient;
