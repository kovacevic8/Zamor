/**
 * A stand-in for `@/lib/api/endpoints` that answers the load calls from the fixtures, so the
 * screens run through the real `apiLoadClient` without a network:
 *
 *   vi.mock("@/lib/api/endpoints", () => import("@/test/fixtureEndpoints"));
 *
 * Only the functions the load screens and the session-detail load card call are provided; a
 * test that needs `getSession`, `patchSession`, ... adds its own mocks on top.
 */
import { vi } from "vitest";
import type { ActivityPatch, SessionDetail } from "@/lib/api/types";
import { fixtureLoadClient } from "@/lib/load/fixtureClient";

export const logout = vi.fn().mockResolvedValue(undefined);

export function getWeeklyLoad(start: string) {
  return fixtureLoadClient.getWeeklyLoad(start);
}

export function getSessionLoad(sessionId: string) {
  return fixtureLoadClient.getSessionLoad(sessionId);
}

export function listKbActivities() {
  return fixtureLoadClient.listKbActivities();
}

export function recomputeLoad() {
  return fixtureLoadClient.recompute();
}

/** Records the picker's choice in the fixture state; the returned detail is not used by the load screens. */
export async function patchActivity(
  sessionId: string,
  position: number,
  patch: ActivityPatch,
): Promise<SessionDetail> {
  await fixtureLoadClient.mapActivity(sessionId, position, patch.canonical_id ?? "");
  return { id: sessionId } as SessionDetail;
}
