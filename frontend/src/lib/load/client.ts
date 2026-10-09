/**
 * Data access for the load screens and the session-detail load card.
 *
 * `LoadClient` is the one seam between the hooks/components and the network: the screens use
 * `apiLoadClient` (the typed endpoints in `@/lib/api/endpoints`), the unit tests mock the
 * endpoints module with `src/test/fixtureEndpoints.ts`, which routes the same calls to
 * `fixtureClient.ts`.
 */
import {
  getSessionLoad,
  getWeeklyLoad,
  listKbActivities,
  patchActivity,
  recomputeLoad,
} from "@/lib/api/endpoints";
import type {
  KBActivitiesResponse,
  RecomputeResponse,
  SessionLoadExplanation,
  WeeklySummary,
} from "@/lib/api/types";

export type LoadClient = {
  /** `GET /load/weekly?start=` */
  getWeeklyLoad(start: string): Promise<WeeklySummary>;
  /** `GET /load/sessions/{id}` */
  getSessionLoad(sessionId: string): Promise<SessionLoadExplanation>;
  /** `GET /kb/activities` */
  listKbActivities(): Promise<KBActivitiesResponse>;
  /** `POST /load/recompute` (stale estimates only). */
  recompute(): Promise<RecomputeResponse>;
  /**
   * "Help us understand this drill": maps an unmatched activity to a knowledge-base id through
   * `PATCH /sessions/{id}/activities/{position}` with `{canonical_id}`. The backend records a
   * correction and recomputes the estimate synchronously, so callers simply re-fetch afterwards.
   */
  mapActivity(sessionId: string, activityPosition: number, canonicalId: string): Promise<void>;
};

export const apiLoadClient: LoadClient = {
  getWeeklyLoad(start) {
    return getWeeklyLoad(start);
  },
  getSessionLoad(sessionId) {
    return getSessionLoad(sessionId);
  },
  listKbActivities() {
    return listKbActivities();
  },
  recompute() {
    return recomputeLoad(false);
  },
  async mapActivity(sessionId, activityPosition, canonicalId) {
    await patchActivity(sessionId, activityPosition, { canonical_id: canonicalId });
  },
};

/** The client the hooks use. */
export const loadClient: LoadClient = apiLoadClient;
