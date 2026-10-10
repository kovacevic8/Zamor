/**
 * A stand-in for `@/lib/api/endpoints` that answers the load calls from `loadFixtures.ts`, so
 * the screens and hooks run unchanged without a network:
 *
 *   vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));
 *
 * Every export is a `vi.fn` with the fixture behaviour as its implementation, so a test can
 * queue a failure (`vi.mocked(getWeeklyLoad).mockRejectedValueOnce(...)`) or assert on calls.
 * The fixture week is re-dated to the requested `start`; `FIXTURE_EMPTY_WEEK_START` is empty
 * and `FIXTURE_STALE_WEEK_START` is stale, which gives the screens every state they must
 * render. A choice made through the picker (`patchActivity` with a `canonical_id`) is
 * remembered in memory so the mapped activity disappears from the unmapped list on reload,
 * as it does against the real API; `resetFixtureState()` forgets it and clears call history.
 *
 * Only the functions the load screens and the session-detail load card call are provided; a
 * test that needs `getSession`, `patchSession`, ... adds its own mocks on top.
 */
import { vi } from "vitest";
import type { ActivityPatch, SessionDetail, WeeklySummary } from "@/lib/api/types";
import {
  EMPTY_WEEKLY_LOAD_FIXTURE,
  FIXTURE_EMPTY_WEEK_START,
  FIXTURE_STALE_WEEK_START,
  KB_ACTIVITIES_FIXTURE,
  RECOMPUTE_FIXTURE,
  SESSION_LOAD_EXPLANATION_FIXTURE,
  STALE_WEEKLY_LOAD_FIXTURE,
  WEEKLY_LOAD_FIXTURE,
  redateWeek,
} from "./loadFixtures";

/** Activities mapped through the picker in this process (fixture state only). */
const mappedActivities = new Set<string>();

function mappedKey(sessionId: string, activityPosition: number): string {
  return `${sessionId}:${String(activityPosition)}`;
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

/** Resolves on the next macrotask, so `loading` is observable before the data arrives. */
function settle<T>(value: T): Promise<T> {
  return new Promise((resolve) => {
    setTimeout(() => resolve(value), 0);
  });
}

export const logout = vi.fn(async (): Promise<void> => settle(undefined));

/** `GET /load/weekly?start=`: the fixture week moved to `start` (empty or stale for the two special starts). */
export const getWeeklyLoad = vi.fn((start: string): Promise<WeeklySummary> => {
  if (start === FIXTURE_EMPTY_WEEK_START) return settle(redateWeek(EMPTY_WEEKLY_LOAD_FIXTURE, start));
  if (start === FIXTURE_STALE_WEEK_START) {
    return settle(withoutMapped(redateWeek(STALE_WEEKLY_LOAD_FIXTURE, start)));
  }
  return settle(withoutMapped(redateWeek(WEEKLY_LOAD_FIXTURE, start)));
});

/** `GET /load/sessions/{id}`: the Wednesday explanation under the requested id. */
export const getSessionLoad = vi.fn((sessionId: string) =>
  settle({
    ...SESSION_LOAD_EXPLANATION_FIXTURE,
    estimate: { ...SESSION_LOAD_EXPLANATION_FIXTURE.estimate, session_id: sessionId },
  }),
);

/** `GET /kb/activities` */
export const listKbActivities = vi.fn(() => settle(KB_ACTIVITIES_FIXTURE));

/** `POST /load/recompute` */
export const recomputeLoad = vi.fn(() => settle(RECOMPUTE_FIXTURE));

/**
 * `PATCH /sessions/{id}/activities/{position}`: a `canonical_id` is remembered so the activity
 * leaves the unmapped list; the returned detail is not used by the load screens.
 */
export const patchActivity = vi.fn(
  async (sessionId: string, position: number, patch: ActivityPatch): Promise<SessionDetail> => {
    if (patch.canonical_id) mappedActivities.add(mappedKey(sessionId, position));
    return settle({ id: sessionId } as SessionDetail);
  },
);

/** Forgets picker choices and clears call history (tests call this between cases). */
export function resetFixtureState(): void {
  mappedActivities.clear();
  for (const fn of [logout, getWeeklyLoad, getSessionLoad, listKbActivities, recomputeLoad, patchActivity]) {
    fn.mockClear();
  }
}
